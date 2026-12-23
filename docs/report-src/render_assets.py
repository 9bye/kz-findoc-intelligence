# ruff: noqa: E501
"""Rasterise docs/assets/*.svg to 2x PNG via headless Chrome/Edge (for Confluence)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
CHROME_CANDIDATES = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
)


def find_browser() -> Path:
    for candidate in CHROME_CANDIDATES:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Chrome/Edge not found; pass the binary path as an argument.")


def render(svg_path: Path, browser: Path) -> Path:
    content = svg_path.read_text(encoding="utf-8")
    match = re.search(r'width="(\d+)" height="(\d+)"', content)
    if not match:
        raise ValueError(f"Could not read SVG dimensions from {svg_path.name}")
    width, height = match.groups()
    png_path = svg_path.with_suffix(".png")
    url = svg_path.resolve().as_uri()
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=2",
        f"--window-size={width},{height}",
        f"--screenshot={png_path}",
        url,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if not png_path.exists():
        raise RuntimeError(f"Chrome failed to render {svg_path.name}: {result.stderr[:500]}")
    print(f"{svg_path.name:28s} -> {png_path.name:28s} ({png_path.stat().st_size:,} bytes, {width}x{height} @2x)")
    return png_path


def main() -> None:
    browser = Path(sys.argv[1]) if len(sys.argv) > 1 else find_browser()
    svgs = sorted(ASSETS.glob("*.svg"))
    if not svgs:
        raise SystemExit("No SVG files found in docs/assets")
    for svg in svgs:
        render(svg, browser)


if __name__ == "__main__":
    main()
