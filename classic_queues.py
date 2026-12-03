from typing import Any, Iterator


class QueueObject:
    """Represents an individual node in a doubly linked queue.

    Attributes:
        _data: Data stored in the node.
        previous: Reference to the previous node.
        next_node: Reference to the next node."""

    def __init__(self,
                 data:          Any,
                 previous_node: QueueObject | None = None,
                 next_node:     QueueObject | None = None) -> None:
        """Initialize a queue node.

        Args:
            data: Value to store in the node.
            previous_node: Previous node in the queue.
            next_node: Next node in the queue."""

        self._data:     Any                = data
        self.previous:  QueueObject | None = previous_node
        self.next_node: QueueObject | None = next_node

    @property
    def data(self) -> Any:
        """Return the data stored in the node."""

        return self._data

    def __repr__(self) -> str:
        """Return a developer-friendly representation."""

        return f"QueueObject(data={self._data!r})"


class ClassicQueue:
    """A doubly linked list with queue and indexed insertion operations.

    Attributes:
        _head: First node in the queue.
        _tail: Last node in the queue.
        _size: Number of nodes in the queue."""

    def __init__(self) -> None:
        """Initialize an empty queue."""

        self._head: QueueObject | None = None
        self._tail: QueueObject | None = None
        self._size: int                = 0

    def add_by_index(self,
                     data:  Any,
                     index: int) -> None:
        """Insert an element at a specified index.

        Existing elements at and after the index are shifted logically
        by updating their node references.

        Args:
            data: Value to insert.
            index: Position at which to insert the element.
                Valid range is 0 to the current queue size.

        Raises:
            IndexError: If the index is outside the valid range."""

        self._check_index(index)

        if index == self._size:
            self.append_to_the_end(data)
            return

        current_node = self._node_at(index)
        new_node     = QueueObject(
            data=data,
            previous_node=current_node.previous,
            next_node=current_node
        )

        self._update_previous_node(current_node, new_node)

        current_node.previous = new_node
        self._size += 1

    def _check_index(self,
                     index: int) -> None:
        """Checks if provided index is in range on this queue

        Raises:
            IndexError: In case index is out of queue's range"""

        if not 0 <= index <= self._size:
            raise IndexError(
                f"Index {index} is out of range "
                f"(valid range: 0-{self._size})"
            )

    def _update_previous_node(self,
                              current_node: QueueObject,
                              new_node:     QueueObject) -> None:
        """Updates reference of previous node and head (in case previous node is the first one)

        Args:
            current_node: Current node in the queue.
            new_node: New node in the queue."""

        if current_node.previous is not None:
            current_node.previous.next_node = new_node
        else:
            self._head = new_node

    def append_to_the_end(self,
                          data: Any) -> None:
        """Add an element to the end of the queue.

        Args:
            data: Value to append."""

        new_node = QueueObject(data=data,
                               previous_node=self._tail)

        if self._tail is not None:
            self._tail.next_node = new_node
        else:
            self._head = new_node

        self._tail = new_node
        self._size += 1

    def add_to_the_beginning(self,
                             data: Any) -> None:
        """Add an element to the beginning of the queue.

        Args:
            data: Value to prepend."""

        new_node = QueueObject(data=data,
                               next_node=self._head)

        if self._head is not None:
            self._head.previous = new_node
        else:
            self._tail = new_node

        self._head = new_node
        self._size += 1

    def pop(self) -> Any:
        """Remove and return the last element.

        Returns:
            Data stored in the last node.
        Raises:
            IndexError: If the queue is empty."""

        if self._tail is None:
            raise IndexError("Cannot pop from an empty queue")

        last_node  = self._tail
        self._tail = last_node.previous

        if self._tail is not None:
            self._tail.next_node = None
        else:
            self._head = None

        self._size -= 1
        return last_node.data

    def popleft(self) -> Any:
        """Remove and return the first element.

        Returns:
            Data stored in the first node.
        Raises:
            IndexError: If the queue is empty."""

        if self._head is None:
            raise IndexError("Cannot pop from an empty queue")

        first_node = self._head
        self._head = first_node.next_node

        if self._head is not None:
            self._head.previous = None
        else:
            self._tail = None

        self._size -= 1
        return first_node.data

    def remove_by_index(self,
                        index: int) -> Any:
        """Remove and return an element at a specified index.

        Args:
            index: Index of the element to remove.
        Returns:
            Data stored in the removed node.
        Raises:
            IndexError: If the index is outside the valid range."""

        node = self._node_at(index)

        if node.previous is not None:
            node.previous.next_node = node.next_node
        else:
            self._head = node.next_node

        if node.next_node is not None:
            node.next_node.previous = node.previous
        else:
            self._tail = node.previous

        self._size -= 1

        # Detach the removed node
        node.previous = None
        node.next_node     = None

        return node.data

    def get(self,
            index: int) -> Any:
        """Return the data at a specified index.

        Args:
            index: Index of the element.
        Returns:
            Data stored at the specified index.
        Raises:
            IndexError: If the index is outside the valid range."""

        return self._node_at(index).data

    def _node_at(self,
                 index: int) -> QueueObject:
        """Find a node at a specified index.

        Traversal starts from whichever end is closer.

        Args:
            index: Index of the requested node.
        Returns:
            The node at the specified index.
        Raises:
            IndexError: If the index is outside the valid range."""

        if not 0 <= index < self._size:
            raise IndexError(
                f"Index {index} is out of range "
                f"(valid range: 0-{self._size - 1})"
            )

        start_from_head_as_head_is_closer = index < self._size // 2
        if start_from_head_as_head_is_closer:
            current_node = self._head
            for _ in range(index):
                assert isinstance(current_node, QueueObject)
                current_node = current_node.next_node
        else:
            current_node = self._tail
            for _ in range(self._size - index - 1):
                assert isinstance(current_node, QueueObject)
                current_node = current_node.previous

        assert isinstance(current_node, QueueObject)
        return current_node

    def clear(self) -> None:
        """Remove all elements from the queue."""

        current = self._head

        while current is not None:
            next_node         = current.next_node
            current.previous  = None
            current.next_node = None
            current           = next_node

        self._head = None
        self._tail = None
        self._size = 0

    def is_empty(self) -> bool:
        """Check whether the queue is empty.

        Returns:
            True if the queue contains no elements."""

        return self._size == 0

    def __len__(self) -> int:
        """Return the number of elements."""

        return self._size

    def __bool__(self) -> bool:
        """Return whether the queue contains elements."""

        return not self.is_empty()

    def __iter__(self) -> Iterator[Any]:
        """Iterate over elements from first to last."""

        current = self._head

        while current is not None:
            yield current.data
            current = current.next_node

    def __getitem__(self, index: int) -> Any:
        """Support indexed access using queue[index].

        Args:
            index: Index of the requested element.

        Returns:
            Data stored at the specified index."""

        return self.get(index)

    def __repr__(self) -> str:
        """Return a developer-friendly representation."""

        return f"ClassicQueue([{', '.join(repr(x) for x in self)}])"



def print_queue(queue: ClassicQueue,
                title: str) -> None:
    """Print queue contents and its current size.

    Args:
        queue: Queue to display.
        title: Description of the current operation."""

    print(f"\n{title}")
    print(f"Queue: {queue}")
    print(f"Length: {len(queue)}")
    print(f"Is empty: {queue.is_empty()}")


if __name__ == "__main__":
    print("\n========== BEGINNING ==========")
    queue = ClassicQueue()
    print_queue(queue, "Beginning")

    # 1. Append elements
    print("\n========== APPENDING ==========")

    for value in range(1, 6):
        queue.append_to_the_end(value)

    print_queue(queue, "After appending 1-5")

    # 2. Prepend elements
    print("\n========== PREPENDING ==========")

    queue.add_to_the_beginning(0)
    queue.add_to_the_beginning(-1)

    print_queue(queue, "After prepending 0 and -1")

    # 3. Insert by index
    print("\n========== INSERTION ==========")

    queue.add_by_index(100, 0)
    queue.add_by_index(200, len(queue) // 2)
    queue.add_by_index(300, len(queue))

    print_queue(queue, "After indexed insertions")

    # 4. Get elements by index
    print("\n========== INDEX ACCESS ==========")

    for index in range(len(queue)):
        print(f"queue[{index}] = {queue[index]}")

    # 5. Remove by index
    print("\n========== INDEX REMOVAL ==========")

    index_to_remove = 2
    removed = queue.remove_by_index(index_to_remove)
    print(f"Removed element: {removed}. Element was at index {index_to_remove}")

    print_queue(queue, f"After removing index {index_to_remove}")

    # 6. Pop from the end
    print("\n========== POP ==========")

    removed = queue.pop()
    print(f"Popped element: {removed}")

    print_queue(queue, "After pop")

    # 7. Pop from the beginning
    print("\n========== POPLEFT ==========")

    removed = queue.popleft()
    print(f"Popped element: {removed}")

    print_queue(queue, "After popleft")

    # 8. Iteration
    print("\n========== ITERATION ==========")

    for index, value in enumerate(queue):
        print(f"Element {index}: {value}")

    # 9. Boolean evaluation
    print("\n========== BOOLEAN EVALUATION ==========")

    print(f"bool(queue): {bool(queue)}")

    # 10. Clear
    print("\n========== CLEAR ==========")

    queue.clear()
    print_queue(queue, "After clearing")

    # 11. Empty queue behavior
    print("\n========== EDGE CASES ==========")

    try:
        queue.pop()
    except IndexError as error:
        print(f"Expected exception: {error}")

    try:
        queue.popleft()
    except IndexError as error:
        print(f"Expected exception: {error}")

    try:
        queue.get(0)
    except IndexError as error:
        print(f"Expected exception: {error}")

    try:
        queue.add_by_index(10, 1)
    except IndexError as error:
        print(f"Expected exception: {error}")

    # 12. Final state
    print("\n========== FINAL STATE ==========")

    queue.append_to_the_end("Hello")
    queue.append_to_the_end("World")

    print_queue(queue, "After adding strings")

    print("\nDemonstration completed successfully!")

