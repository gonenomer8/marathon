"""Inline data.js into index.html -> dist/index.html (so encryption covers the data too)."""
from pathlib import Path

here = Path(__file__).resolve().parent
html = (here / "index.html").read_text(encoding="utf-8")
data = (here / "data.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
tag = '<script src="data.js"></script>'
assert tag in html, "data.js script tag not found in index.html"
out = here / "dist"
out.mkdir(exist_ok=True)
import json, os
api = os.environ.get("API_URL", "").strip()
cfg = "window.API_URL = " + json.dumps(api) + ";\n"
pub = here / "signup_pubkey.pem"
cfg += "window.SIGNUP_KEY = " + json.dumps(pub.read_text(encoding="utf-8") if pub.exists() else "") + ";\n"
(out / "index.html").write_text(html.replace(tag, "<script>\n" + cfg + data + "\n</script>"), encoding="utf-8")
print("dist/index.html built")
