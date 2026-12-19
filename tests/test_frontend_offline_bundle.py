from pathlib import Path
import re

WEB_DIST = Path(r"D:\ai\score-studio\dist\AI扒谱工作室\app\web_dist")

BANNED_CDNS = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
    "cdnjs.cloudflare.com",
)


def test_web_dist_zero_external_urls():
    assert (WEB_DIST / "index.html").is_file(), "web_dist/index.html missing"
    font_dir = WEB_DIST / "font"
    assert font_dir.is_dir() and any(font_dir.glob("Bravura*")), "Local Bravura music font missing in web_dist/font"

    for f in WEB_DIST.rglob("*"):
        if f.is_file() and f.suffix.lower() in (".html", ".css", ".js"):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for cdn in BANNED_CDNS:
                assert cdn not in txt, f"Found banned external CDN '{cdn}' in {f.name}"
