import os
import socket
import http.server
import socketserver
import urllib.parse

# Define the folders you want to share from your PC
# Key: The URL route name, Value: Absolute path to the local folder
SHARED_FOLDERS = {
    "s1": r"C:\Users\DY\Downloads\Wednesday.S01.2022.WEB-DLRip.x264.960x(semen_52-TNC)",
    "s2": r"C:\Users\DY\Downloads\Wednesday.S02.2025.WEB-DLRip.x264.960x(semen_52-TNC)",
}


class RobustHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):

  def do_GET(self):
    # Decode URL-encoded characters (like %20 for spaces, etc.)
    parsed_path = urllib.parse.urlparse(self.path)
    decoded_path = urllib.parse.unquote(parsed_path.path)

    # Root page: show links to the shared folders
    if decoded_path == "/" or decoded_path == "":
      self.send_response(200)
      self.send_header("Content-type", "text/html; charset=utf-8")
      self.end_headers()

      html = "<html><head><title>PC File Share</title></head><body>"
      html += "<h2>Available Folders to Download:</h2><ul>"
      for key in SHARED_FOLDERS:
        html += f'<li><a href="/folder/{key}/">{key}</a></li>'
      html += "</ul></body></html>"
      self.wfile.write(html.encode("utf-8"))
      return

    # Handle requests for specific shared folders
    if decoded_path.startswith("/folder/"):
      parts = decoded_path.split("/")
      if len(parts) >= 3:
        folder_key = parts[2]
        if folder_key in SHARED_FOLDERS:
          target_dir = SHARED_FOLDERS[folder_key]
          sub_path = "/".join(parts[3:])

          # Map the request directly to the target directory
          self.directory = target_dir
          # Rewrite path so SimpleHTTPRequestHandler looks inside target_dir
          self.path = "/" + sub_path

    return super().do_GET()


def get_local_ip():
  s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  try:
    s.connect(("8.8.8.8", 80))
    ip = s.getsockname()[0]
  except Exception:
    ip = "127.0.0.1"
  finally:
    s.close()
  return ip


def run_server(port=8000):
  local_ip = "192.168.0.110"
  server_address = ("", port)
  httpd = socketserver.TCPServer(server_address, RobustHTTPRequestHandler)

  print(f"[INFO] HTTP Server started!")
  print(f"[INFO] Open this URL on your phone's browser:")
  print(f"       http://{local_ip}:{port}/")
  print(f"[INFO] Press Ctrl+C to stop the server.\n")

  try:
    httpd.serve_forever()
  except KeyboardInterrupt:
    print("\n[INFO] Server stopped.")


if __name__ == "__main__":
  run_server()