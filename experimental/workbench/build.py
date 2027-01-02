"""Build the portable local test workbench. No network dependencies."""
from pathlib import Path
import base64
import hashlib
ROOT = Path(__file__).resolve().parent
src = ROOT / "src"
vendor = ROOT / "vendor"
worker = "\n".join(p.read_text(encoding="utf-8") for p in (
    vendor / "sql-wasm.js", vendor / "sql-wasm-bytes.js", vendor / "xlsx-0.20.3-mini.min.js",
    src / "recipe.js", src / "engine.js", src / "xlsx-adapter.js", src / "evidence-xlsx.js", src / "engine-extension.js",
))
ui = "\n".join(p.read_text(encoding="utf-8") for p in (src / "recipe.js", src / "ui.js"))
if "</script" in worker.lower() or "</script" in ui.lower():
    raise ValueError("Unexpected script delimiter in bundled source")
style = (src / "workbench.css").read_text(encoding="utf-8")


def content_hash(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


csp = (f"default-src 'none'; script-src 'wasm-unsafe-eval' {content_hash(worker)} {content_hash(ui)}; "
       f"worker-src blob:; style-src {content_hash(style)}; connect-src 'none'; img-src data:; "
       "font-src 'none'; base-uri 'none'; form-action 'none';")
html = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="' + csp + '">'
        '<title>Export Replay | Deterministic Data Auditing</title><style>' +
        style + '</style></head><body>' +
        (src / "ui-body.html").read_text(encoding="utf-8") +
        '<script id="worker-source" type="text/plain">' + worker +
        '</script><script>' + ui + '</script><!-- sql.js 1.13.0 distribution license:\n' +
        (vendor / "LICENSE-sql.js.txt").read_text(encoding="utf-8") + "\nSheetJS CE 0.20.3 (Apache-2.0):\n" + (vendor / "LICENSE-sheetjs.txt").read_text(encoding="utf-8") + '\n--></body></html>')
(ROOT / "index.html").write_text(html, encoding="utf-8", newline="\n")
print("Built", ROOT / "index.html")
