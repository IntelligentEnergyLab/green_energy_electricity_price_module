from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).parent / "frontend"


class PortalHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def send_head(self):
        path = self.translate_path(self.path)
        if self.path.startswith("/case/") and not Path(path).is_file():
            self.path = "/index.html"
        return super().send_head()


if __name__ == "__main__":
    print("Module8 unified portal: http://127.0.0.1:5180")
    ThreadingHTTPServer(("127.0.0.1", 5180), PortalHandler).serve_forever()
