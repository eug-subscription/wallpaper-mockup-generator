"""Serve a contact sheet locally and save Good/Bad marks to its folder's marks.json.

make review             # the test set: scripts/out/testset/; then open http://127.0.0.1:8765/contact-sheet.html
make review-library     # the library mockups: scripts/out/library/ (scripts/library_review.py), on port 8766
"""

import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "scripts" / "out" / (sys.argv[1] if len(sys.argv) > 1 else "testset")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
MAX_BODY = 1_000_000


class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 - http.server naming
        if self.path != "/marks":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_BODY:
            self.send_error(413)
            return
        try:
            marks = json.loads(self.rfile.read(length))
            if not isinstance(marks, dict):
                raise ValueError("marks must be an object")
        except ValueError:
            self.send_error(400)
            return
        (OUT / "marks.json").write_text(json.dumps(marks, indent=1, ensure_ascii=False))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), partial(Handler, directory=str(OUT)))
    print(f"Open http://127.0.0.1:{PORT}/contact-sheet.html   (Ctrl+C to stop; marks go to {OUT / 'marks.json'})")
    server.serve_forever()


if __name__ == "__main__":
    main()
