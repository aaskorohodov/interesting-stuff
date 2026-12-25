import os
import sys
import time
import ctypes
import platform
import subprocess
import statistics

from typing import Any
from dataclasses import dataclass
from multiprocessing import Process
from multiprocessing.sharedctypes import RawArray, RawValue

CounterArray = Any
StopFlag     = Any
 
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StressTestReport:
    """Immutable summary metrics produced after a stress test run

    Attributes:
        os_name: Name of the operating system
        python_version: Python interpreter version string
        physical_cores: Number of physical CPU cores
        logical_threads: Number of logical CPU threads
        workers: Number of worker processes used
        elapsed_seconds: Total time elapsed during the test
        total_iterations: Total number of iterations performed
        effective_rate: Average iterations per second
        baseline_speed: Average iterations per second during baseline period
        final_interval_speed: Iterations per second in the last interval
        min_rate: Minimum iterations per second observed
        median_rate: Median iterations per second observed
        max_rate: Maximum iterations per second observed
        jitter_cv_pct: Coefficient of variation for rate jitter
        avg_perf_pct: Average performance relative to baseline
        tail_avg_perf_pct: Average performance during the tail period
        min_perf_pct: Minimum performance relative to baseline"""

    os_name: str
    python_version: str
    physical_cores: int
    logical_threads: int
    workers: int
    elapsed_seconds: float
    total_iterations: int
    effective_rate: float
    baseline_speed: float
    final_interval_speed: int
    min_rate: int | None
    median_rate: float | None
    max_rate: int | None
    jitter_cv_pct: float | None
    avg_perf_pct: float | None
    tail_avg_perf_pct: float | None
    min_perf_pct: float | None


class _WorkerPool:
    """Encapsulates worker processes and lock-free shared counter state"""

    def __init__(self,
                 worker_count: int) -> None:
        """Initialize shared memory slots for worker counters and stop flag

        Args:
            worker_count: Number of worker processes to manage"""

        self._worker_count: int            = max(1, worker_count)
        self._counts:       CounterArray   = RawArray(ctypes.c_ulonglong, self._worker_count)
        self._stop_flag:    StopFlag       = RawValue(ctypes.c_ubyte, 0)
        self._processes:    list[Process]  = []

    @property
    def worker_count(self) -> int:
        """Return the number of configured workers

        Returns:
            The number of worker processes"""

        return self._worker_count

    @staticmethod
    def _worker_loop(worker_id:      int,
                     counts:         CounterArray,
                     stop_flag:      StopFlag,
                     batch_size:     int) -> None:
        """Run a tight CPU-bound loop, publishing progress per batch

        Args:
            worker_id: Slot index in the shared counter array
            counts: Shared array holding per-worker iteration totals
            stop_flag: Shared byte flag signaling workers to exit
            batch_size: Iterations per inner compute batch
        Returns:
            None"""

        local_count: int = 0
        accumulator: int = 1 + worker_id

        while True:
            for _ in range(batch_size):
                accumulator = (accumulator * 1664525 + 1013904223) & 0xFFFFFFFF
            local_count += batch_size
            counts[worker_id] = local_count

            if stop_flag.value:
                break

    def start(self,
              batch_size: int = 1_000_000) -> None:
        """Spawn all worker processes and reset counters

        Args:
            batch_size: Iterations per worker batch before checking stop flag
        Returns:
            None"""

        self.stop()
        self._stop_flag.value = 0

        for worker_id in range(self._worker_count):
            self._counts[worker_id] = 0
            process = Process(
                target=self._worker_loop,
                args=(worker_id, self._counts, self._stop_flag, batch_size),
            )
            process.start()
            self._processes.append(process)

    def read_total(self) -> int:
        """Return the sum of iterations across all workers

        Returns:
            The total number of iterations performed by all workers"""

        total: int = 0
        for index in range(self._worker_count):
            total += int(self._counts[index])
        return total

    def stop(self,
             join_timeout: float = 3.0) -> None:
        """Signal workers to stop and reap any lingering processes

        Args:
            join_timeout: Seconds to wait for graceful exit before terminate
        Returns:
            None"""

        if not self._processes:
            return

        self._stop_flag.value = 1
        for process in self._processes:
            process.join(timeout=join_timeout)
            if process.is_alive():
                process.terminate()
                process.join()
        self._processes.clear()


class CPUStressTester:

    @staticmethod
    def get_physical_core_count() -> int:
        """Best-effort physical core count; falls back to logical CPU count

        Returns:
            The number of physical CPU cores"""

        logical: int = max(1, os.cpu_count() or 1)
        if platform.system() == "Windows":
            try:
                command: list[str] = [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    (
                        "(Get-CimInstance -ClassName Win32_Processor "
                        "| Measure-Object -Property NumberOfCores -Sum).Sum"
                    ),
                ]
                output: str = subprocess.check_output(command, text=True, timeout=3).strip()
                cores:  int = int(output)
                if cores > 0:
                    return cores
            except Exception:
                pass
        return logical

    @staticmethod
    def _row(label: str, value: str, val_w: int = 25) -> str:
        """Format a table row.
        ``label`` is left‑aligned in 32‑character width, ``value`` is right‑aligned in
        ``val_w`` characters.
        """
        return f"{label:<32} {value:>{val_w}}"

    """Stress-tests the CPU with lock-free per-worker counters and tracks stability

    Attributes:
        _duration: Target test runtime in seconds
        _physical_cores: Detected physical CPU core count
        _logical_threads: Detected logical CPU thread count
        _pool: Encapsulated worker process pool"""

    def __init__(self,
                 duration:          int,
                 workers:           int | None = None,
                 warmup_seconds:    float      = 3.0,
                 baseline_fraction: float      = 0.15,
                 tail_fraction:     float      = 0.20,
                 batch_size:        int        = 1_000_000) -> None:
        """Initialize the stress tester configuration and tracking state

        Args:
            duration: Target runtime in seconds
            workers: Explicit worker count, or None to use all logical threads
            warmup_seconds: Initial period excluded from baseline averaging
            baseline_fraction: Fraction of duration defining baseline end
            tail_fraction: Trailing fraction of samples used for sustained drop
            batch_size: Iterations per worker batch before checking stop flag"""

        self._duration:        int   = max(1, int(duration))
        self._physical_cores:  int   = self.get_physical_core_count()
        self._logical_threads: int   = max(1, os.cpu_count() or 1)
        worker_count:          int   = max(1, int(workers)) if workers is not None else self._logical_threads
        self._batch_size:      int   = max(1, int(batch_size))

        self._warmup_seconds: float = min(max(0.0, warmup_seconds), self._duration * 0.05)
        self._baseline_end:   float = max(self._warmup_seconds + 2.0, self._duration * baseline_fraction)
        self._tail_fraction:  float = tail_fraction

        self._pool: _WorkerPool = _WorkerPool(worker_count)

        self._start_time:     float = 0.0
        self._actual_elapsed: float = 0.0

        # Baseline calculation state
        self._baseline_sum:        float = 0.0
        self._baseline_samples:    int   = 0
        self._baseline_avg:        float = 0.0
        self._is_baseline_ready:   bool  = False

        # Throughput and performance tracking
        self._delta_history: list[int]   = []
        self._perf_history:  list[float] = []
        self._min_perf:      float       = 100.0
        self._final_delta:   int         = 0

    @property
    def physical_cores(self) -> int:
        """Return detected physical core count

        Returns:
            The number of physical CPU cores"""

        return self._physical_cores

    @property
    def logical_threads(self) -> int:
        """Return detected logical thread count

        Returns:
            The number of logical CPU threads"""

        return self._logical_threads

    @property
    def worker_count(self) -> int:
        """Return active worker count

        Returns:
            The number of worker processes"""

        return self._pool.worker_count

    def _reset_metrics(self) -> None:
        """Reset per-run baseline and history accumulators

        Returns:
            None"""

        self._start_time        = 0.0
        self._actual_elapsed    = 0.0
        self._baseline_sum      = 0.0
        self._baseline_samples  = 0
        self._baseline_avg      = 0.0
        self._is_baseline_ready = False
        self._delta_history.clear()
        self._perf_history.clear()
        self._min_perf          = 100.0
        self._final_delta       = 0

    def _update_baseline(self,
                         elapsed: float,
                         delta: int) -> None:
        """Accumulate baseline samples after warm-up and finalize once ready

        Args:
            elapsed: Seconds elapsed since test start
            delta: Iterations completed in the latest interval
        Returns:
            None"""

        if delta <= 0:
            return
        if self._warmup_seconds <= elapsed < self._baseline_end:
            self._baseline_sum += delta
            self._baseline_samples += 1
        elif elapsed >= self._baseline_end and not self._is_baseline_ready and self._baseline_samples > 0:
            self._baseline_avg = self._baseline_sum / self._baseline_samples
            self._is_baseline_ready = True

    def _calculate_rate_metrics(self) -> dict[str, Any]:
        """Calculate min, max, median, and jitter of the iteration rates

        Returns:
            Dictionary containing rate metrics"""

        min_rate:    int | None   = min(self._delta_history) if self._delta_history else None
        max_rate:    int | None   = max(self._delta_history) if self._delta_history else None
        median_rate: float | None = statistics.median(self._delta_history) if self._delta_history else None

        jitter_cv_pct: float | None = None
        if len(self._delta_history) > 1:
            mean_delta: float = statistics.mean(self._delta_history)
            if mean_delta > 0:
                jitter_cv_pct = (statistics.stdev(self._delta_history) / mean_delta) * 100.0

        return {
            "min":    min_rate,
            "max":    max_rate,
            "median": median_rate,
            "jitter": jitter_cv_pct
        }

    def _calculate_perf_metrics(self) -> dict[str, Any]:
        """Calculate average, tail, and minimum performance relative to baseline

        Returns:
            Dictionary containing performance metrics"""

        avg_perf_pct:      float | None = None
        tail_avg_perf_pct: float | None = None
        min_perf_pct:      float | None = None

        if self._perf_history:
            avg_perf_pct:      float = sum(self._perf_history) / len(self._perf_history)
            tail_count:        int = max(1, int(len(self._perf_history) * self._tail_fraction))
            tail_avg_perf_pct: float = sum(self._perf_history[-tail_count:]) / tail_count
            min_perf_pct:      float = self._min_perf

        return {
            "avg":  avg_perf_pct,
            "tail": tail_avg_perf_pct,
            "min":  min_perf_pct
        }

    def _build_report(self,
                      final_delta:      int,
                      total_iterations: int) -> StressTestReport:
        """Compute summary statistics from collected samples

        Args:
            final_delta: Iterations recorded in the final interval
            total_iterations: Cumulative iterations across all workers

        Returns:
            Populated StressTestReport dataclass"""

        elapsed: float = max(self._actual_elapsed, 1e-9)
        effective_rate: float = total_iterations / elapsed

        rate_metrics: dict[str, Any] = self._calculate_rate_metrics()
        perf_metrics: dict[str, Any] = self._calculate_perf_metrics()

        return StressTestReport(
            os_name=platform.system(),
            python_version=platform.python_version(),
            physical_cores=self._physical_cores,
            logical_threads=self._logical_threads,
            workers=self._pool.worker_count,
            elapsed_seconds=self._actual_elapsed,
            total_iterations=total_iterations,
            effective_rate=effective_rate,
            baseline_speed=self._baseline_avg,
            final_interval_speed=final_delta,
            min_rate=rate_metrics["min"],
            median_rate=rate_metrics["median"],
            max_rate=rate_metrics["max"],
            jitter_cv_pct=rate_metrics["jitter"],
            avg_perf_pct=perf_metrics["avg"],
            tail_avg_perf_pct=perf_metrics["tail"],
            min_perf_pct=perf_metrics["min"],
        )

    def _print_report(self, report: StressTestReport) -> None:
        """Pretty-print a :class:`~StressTestReport` instance.
        """
        width = 58
        val_w = 25
        # Delegate to sub‑methods for readability
        CPUStressTester._print_header(report, width, val_w)
        CPUStressTester._print_rate_section(report, width, val_w)
        CPUStressTester._print_perf_section(report, width, val_w)
        CPUStressTester._print_footer(width)
        CPUStressTester._print_footer(width)

    # ---------------------------------------------------------------------
    @staticmethod
    def _print_header(report: StressTestReport, width: int, val_w: int) -> None:
        """Print the initial block of the report."""
        print("\n" + "=" * width)
        print(f"{'STRESS TEST SUMMARY':^{width}}")
        print("=" * width)
        print(CPUStressTester._row("OS / Python:", f"{report.os_name} / {report.python_version}", val_w))
        print(CPUStressTester._row("Physical Cores / Logical:", f"{report.physical_cores} / {report.logical_threads}", val_w))
        print(CPUStressTester._row("Active Workers / Elapsed:", f"{report.workers} / {report.elapsed_seconds:.2f}s", val_w))
        print(CPUStressTester._row("Total Iterations:", f"{report.total_iterations:,}", val_w))
        print(CPUStressTester._row("Effective Avg Rate:", f"{report.effective_rate:,.0f}/s", val_w))
        print(CPUStressTester._row("Baseline Speed:", f"{report.baseline_speed:,.0f}/s", val_w))
        print(CPUStressTester._row("Final Interval Speed:", f"{report.final_interval_speed:,}/s", val_w))

    @staticmethod
    def _print_rate_section(report: StressTestReport, width: int, val_w: int) -> None:
        """Print the rate statistics if they are available."""
        if report.min_rate is not None and report.median_rate is not None and report.max_rate is not None:
            print("-" * width)
            print(
                CPUStressTester._row(
                    "Min / Median / Max Rate:",
                    f"{report.min_rate:,} / {report.median_rate:,.0f} / {report.max_rate:,}",
                    val_w,
                )
            )
            cv_text = f"{report.jitter_cv_pct:.2f}%" if report.jitter_cv_pct is not None else "n/a"
            print(CPUStressTester._row("Rate Jitter (CV):", cv_text, val_w))

    @staticmethod
    def _print_perf_section(report: StressTestReport, width: int, val_w: int) -> None:
        """Print performance metrics or a baseline status message."""
        print("-" * width)
        if (
                report.avg_perf_pct is not None
                and report.tail_avg_perf_pct is not None
                and report.min_perf_pct is not None
        ):
            print(CPUStressTester._row("Avg Performance vs Base:", f"{report.avg_perf_pct:.2f}%", val_w))
            print(CPUStressTester._row("Tail Avg (Final ~20%):", f"{report.tail_avg_perf_pct:.2f}%", val_w))
            print(CPUStressTester._row("Min Performance vs Base:", f"{report.min_perf_pct:.2f}%", val_w))
            print(CPUStressTester._row("Peak Drop vs Base:", f"{100.0 - report.min_perf_pct:.2f}%", val_w))
            print(CPUStressTester._row("Sustained Drop (Tail):", f"{100.0 - report.tail_avg_perf_pct:.2f}%", val_w))
        else:
            print(CPUStressTester._row("Baseline Status:", "Not enough samples collected", val_w))
        print("=" * width)

    @staticmethod
    def _print_footer(width: int) -> None:
        """Placeholder for any footer logic.

        The original implementation printed the final separator line in
        :py:meth:`_print_perf_section`.  The method is kept to preserve the
        refactoring structure and to allow future extension without
        touching the main report logic.
        """
        # No additional output is needed currently.
        pass

    def _setup_test(self) -> None:
        """Initialize test state and print header"""

        self._reset_metrics()
        self._pool.start(batch_size=self._batch_size)
        self._start_time = time.monotonic()

        print(
            f"Starting stress test: {self._pool.worker_count} workers "
            f"({self._physical_cores} physical / {self._logical_threads} logical), "
            f"PID {os.getpid()}, target {self._duration}s"
        )
        print(f"{'Remaining':<12} | {'Delta (Iter/s)':<18} | {'Baseline (Avg)':<18} | {'Perf vs Base':<12}")
        print("-" * 70)

    def _run_loop(self) -> None:
        """Main timing loop for the stress test"""

        last_total: int = 0
        next_tick: float = self._start_time + 1.0

        while True:
            # Sleep until the next second‑mark tick.
            self._wait_for_next_tick(next_tick)
            next_tick += 1.0

            elapsed: float = time.monotonic() - self._start_time
            current_total: int = self._pool.read_total()
            delta: int = max(0, current_total - last_total)
            last_total = current_total
            self._final_delta = delta

            self._process_tick(elapsed, delta)

            if elapsed >= self._duration:
                break

    def _wait_for_next_tick(self, next_tick: float) -> None:
        """Sleep until the supplied *next_tick* timestamp.

        The loop in :meth:`_run_loop` generates a ``next_tick`` value that is
        always one second ahead of the previous value.  This helper simply
        performs the ``time.sleep`` calculation and blocks if necessary.
        """

        now: float = time.monotonic()
        sleep_for: float = next_tick - now
        if sleep_for > 0:
            time.sleep(sleep_for)

    def _process_tick(self,
                      elapsed: float,
                      delta: int) -> None:
        """Update metrics and print progress for a single time interval"""

        self._delta_history.append(delta)
        self._update_baseline_and_perf(elapsed, delta)
        baseline_str, perf_str, remaining = self._format_tick_output(elapsed, delta)
        self._write_tick_output(remaining, delta, baseline_str, perf_str)

    def _update_baseline_and_perf(self, elapsed: float, delta: int) -> None:
        """Update baseline metrics and store performance history.

        This method is split from the original :meth:`_process_tick` to keep
        responsibilities clear: baseline updates are handled in
        :meth:`_update_baseline`, while performance calculations are added
        here when the baseline is ready.
        """

        self._update_baseline(elapsed, delta)
        if self._is_baseline_ready and self._baseline_avg > 0:
            perf_pct: float = (delta / self._baseline_avg) * 100.0
            self._perf_history.append(perf_pct)
            if perf_pct < self._min_perf:
                self._min_perf = perf_pct

    def _format_tick_output(self, elapsed: float, delta: int) -> tuple[str, str, int]:
        """Prepare string components for the progress line.

        Returns a tuple of ``(baseline_str, perf_str, remaining_seconds)``.
        """

        remaining: int = max(0, int(self._duration - elapsed))
        if self._is_baseline_ready and self._baseline_avg > 0:
            baseline_str: str = f"{self._baseline_avg:,.0f}"
            perf_pct: float = (delta / self._baseline_avg) * 100.0
            perf_str: str = f"{perf_pct:>10.1f}%"
        else:
            baseline_str = "Warming/Calc..." if elapsed < self._baseline_end else "No baseline"
            perf_str = "---"
        return baseline_str, perf_str, remaining

    def _write_tick_output(self, remaining: int, delta: int, baseline_str: str, perf_str: str) -> None:
        """Render a single progress tick to stdout."""

        sys.stdout.write(
            f"\r{remaining:<12} | {delta:<18,} | {baseline_str:<18} | {perf_str:<12}   "
        )
        sys.stdout.flush()

    def _cleanup(self) -> None:
        """Stop workers and record actual elapsed time"""

        self._pool.stop()
        self._actual_elapsed = time.monotonic() - self._start_time

    def _finalize_test(self) -> StressTestReport:
        """Build and print the final report"""

        total_iterations: int = self._pool.read_total()
        report: StressTestReport = self._build_report(self._final_delta, total_iterations)
        self._print_report(report)
        print("Test complete.")
        return report

    def run(self) -> StressTestReport:
        """Execute the stress test loop and return the summary report

        Returns:
            StressTestReport for the completed or interrupted run"""

        self._setup_test()
        try:
            self._run_loop()
        except KeyboardInterrupt:
            print("\n\nTest interrupted by user.")
        finally:
            self._cleanup()

        return self._finalize_test()


if __name__ == "__main__":
    tester = CPUStressTester(duration=20)
    tester.run()