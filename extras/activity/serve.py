"""Optional local-only preview for installations without a review site."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import activity
import frames


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        if self.headers.get("Host") not in (
            "127.0.0.1:8787",
            "localhost:8787",
        ):
            self.send_error(404)
            return
        if request.path in ("/", "/activity", "/gallery"):
            body = activity.render(request.query, request.path == "/gallery").encode()
            mime = "text/html; charset=utf-8"
        else:
            body = frames.image(request.path, activity.BASE, activity.STATE, activity.CAPTURE)
            if not body:
                self.send_error(404)
                return
            mime = "image/jpeg"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8787), Handler).serve_forever()
