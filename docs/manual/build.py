#!/usr/bin/env python3
"""Prints the HamBird manual to PDF: manual.en.html and manual.de.html become
hambird-manual-en.pdf and hambird-handbuch-de.pdf beside this script.

Needs a Chromium browser (Google Chrome, Chromium or Edge; set CHROME to its program if it is not
found) and the Python package pypdf. Each language is printed twice: the first print shows on which
page every chapter starts, the second carries these numbers in the table of contents.

    python3 build.py [version]

The version is printed on the cover; without one it is read from the Android app.
"""
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
OUTPUT = {"en": "hambird-manual-en.pdf", "de": "hambird-handbuch-de.pdf"}
MONTHS = {
    "en": "January February March April May June July August September October November December".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
}
BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome", "chromium", "chromium-browser", "microsoft-edge",
]


def browser() -> str:
    for candidate in [os.environ.get("CHROME", "")] + BROWSERS:
        if candidate and (os.path.isfile(candidate) or shutil.which(candidate)):
            return candidate
    sys.exit("No Chromium browser found. Set CHROME to its program.")


def app_version() -> str:
    gradle = HERE.parent.parent / "app" / "android" / "app" / "build.gradle.kts"
    found = re.search(r'versionName = "([^"]+)"', gradle.read_text(encoding="utf-8"))
    return found.group(1) if found else ""


def print_pdf(html: str, target: Path) -> None:
    """Prints the page to target. The page lies beside this script so that its pictures and fonts load."""
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=HERE, delete=False, encoding="utf-8") as page:
        page.write(html)
    try:
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run(
                [browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={profile}",
                 "--virtual-time-budget=10000", f"--print-to-pdf={target}", Path(page.name).as_uri()],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    finally:
        os.unlink(page.name)


def build(language: str, version: str) -> Path:
    today = datetime.date.today()
    html = (HERE / f"manual.{language}.html").read_text(encoding="utf-8")
    html = html.replace("{{version}}", version).replace("{{date}}", f"{MONTHS[language][today.month - 1]} {today.year}")

    # first print: every chapter carries an invisible mark with its id
    marked = re.sub(r'<h1 id="([\w-]+)">', r'<h1 id="\1"><span class="mark">[[\1]]</span>', html)
    with tempfile.TemporaryDirectory() as folder:
        draft = Path(folder) / "draft.pdf"
        print_pdf(marked, draft)
        pages = {}
        for number, page in enumerate(PdfReader(str(draft)).pages, start=1):
            for chapter in re.findall(r"\[\[([\w-]+)\]\]", page.extract_text() or ""):
                pages.setdefault(chapter, number)

    missing = [chapter for chapter in re.findall(r'data-for="([\w-]+)"', html) if chapter not in pages]
    if missing:
        sys.exit(f"{language}: no page found for {', '.join(missing)}")
    final = re.sub(r'data-for="([\w-]+)"></span>', lambda m: f'data-for="{m.group(1)}">{pages[m.group(1)]}</span>', html)
    target = HERE / OUTPUT[language]
    print_pdf(final, target)
    print(f"{target.name}: {len(PdfReader(str(target)).pages)} pages")
    return target


if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else app_version()
    for language in OUTPUT:
        build(language, version)
