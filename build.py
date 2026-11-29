"""Inline data.js into index.html -> dist/index.html (so encryption covers the data too)."""
from pathlib import Path

here = Path(__file__).resolve().parent
html = (here / "index.html").read_text(encoding="utf-8")
data = (here / "data.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
tag = '<script src="data.js"></script>'
assert tag in html, "data.js script tag not found in index.html"
out = here / "dist"
out.mkdir(exist_ok=True)
(out / "index.html").write_text(html.replace(tag, "<script>\n" + data + "\n</script>"), encoding="utf-8")
print("dist/index.html built")
