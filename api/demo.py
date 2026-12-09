"""Run the shared Python checks on predefined fictional inputs only."""
import json
from http.server import BaseHTTPRequestHandler

from export_replay_app import check_arrivals, run_replay_case


def run_sample(sample):
    if sample in ("shops-missing", "shops-complete"):
        return check_arrivals({"sample": "missing" if sample == "shops-missing" else "complete"})
    if sample == "equal-total":
        return run_replay_case("equal-counts")
    raise ValueError("Choose one of the available fictional samples.")


class handler(BaseHTTPRequestHandler):
    def reply(self, status, result):
        body = json.dumps(result).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/demo":
            self.reply(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.reply(415, {"error": "The demo accepts a sample name, not a file."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256:
                raise ValueError("Send one sample name only.")
            request = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(request, dict) or set(request) != {"sample"} or not isinstance(request["sample"], str):
                raise ValueError("The demo accepts a sample name, not a file.")
            self.reply(200, run_sample(request["sample"]))
        except (UnicodeError, json.JSONDecodeError):
            self.reply(400, {"error": "Could not read the sample request."})
        except ValueError as error:
            self.reply(400, {"error": str(error)})
