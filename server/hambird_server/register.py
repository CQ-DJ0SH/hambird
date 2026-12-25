"""The register of German call signs (Rufzeichenliste of the Bundesnetzagentur), for a server that
recognises the call signs itself: only call signs in it count, and it gives the caller's name.

The Bundesnetzagentur publishes the register as a PDF of some 700 pages. It is fetched and read
once into a small text file, one line per call sign: call sign, licence class, name, separated by
tabs. The addresses that the register also holds are not kept, and the PDF is deleted afterwards.
Reading takes a few minutes on a Raspberry Pi and needs the package `pypdf`, so it runs as a
process of its own:

    python -m hambird_server.register <url or file.pdf> <cache.txt>

prints the number of call signs. The format of the cache is that of tmv71-remote's first columns.
"""
from __future__ import annotations

import os
import re
import sys
import urllib.request

URL = ("https://data.bundesnetzagentur.de/Bundesnetzagentur/SharedDocs/Downloads/DE/Sachgebiete/Telekommunikation/"
       "Unternehmen_Institutionen/Frequenzen/Amateurfunk/Rufzeichenliste/rufzeichenliste_afu.pdf")
MAX_BYTES = 60 * 1024 * 1024

_CALL = r"D[A-R]\d[A-Z]{1,3}"
# an entry reads "CALL, CLASS, NAME; STREET, ZIP CITY"; it ends where the next one or the page footer starts
_ENTRY = re.compile(rf"({_CALL}),\s*([A-Z0-9]{{1,3}}),\s*(.*?)\s*(?=(?:{_CALL},)|Seite \d|$)", re.S)
_ZIP = re.compile(r"\b\d{5}\s+")
_WRAP = re.compile(r"(?<=[A-Za-zÄÖÜäöüß])- (?=[A-ZÄÖÜa-zäöüß])")       # a word hyphenated at a column break


def name_of(rest: str) -> str:
    """'Name; Street, ZIP City' -> the name. Most entries put a semicolon after the holder, some
    (clubs, repeaters) only a comma before the address; names themselves carry no comma."""
    rest = _WRAP.sub("-", re.sub(r"\s+", " ", rest).strip())
    if ";" in rest:
        rest = rest.split(";", 1)[0]
    else:
        zip_ = _ZIP.search(rest)
        if zip_ and "," in rest[:zip_.start()]:
            rest = rest[:rest.index(",")]
    return rest.strip()[:60]


def entries(text: str) -> dict:
    """The call signs of a piece of the register's text: call sign -> (class, name). A call sign
    whose entry cannot be read is still in it, without details."""
    found = {call: ("", "") for call in re.findall(rf"({_CALL}),", text)}
    for m in _ENTRY.finditer(text):
        found[m.group(1)] = (m.group(2), name_of(m.group(3)))
    return found


def fetch(url: str, dest: str) -> None:
    if not url.startswith("https://"):
        raise ValueError("the register is fetched over https only")
    req = urllib.request.Request(url, headers={"User-Agent": "hambird-server"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        size = 0
        while chunk := r.read(1 << 16):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError("the file is larger than a register can be")
            f.write(chunk)
    with open(dest, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise ValueError("what was fetched is not a PDF")


def build(pdf_path: str, cache: str) -> int:
    """Reads the PDF page by page into the cache and returns the number of call signs."""
    from pypdf import PdfReader                 # only needed here
    found: dict = {}
    for page in PdfReader(pdf_path).pages:
        found.update(entries(page.extract_text() or ""))
    if len(found) < 1000:
        raise ValueError(f"only {len(found)} call signs found: this is not the register")
    tmp = cache + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for call in sorted(found):
            f.write("\t".join((call, *found[call])) + "\n")
    os.replace(tmp, cache)
    return len(found)


def main(source: str, cache: str) -> int:
    pdf = source
    if source.startswith("http"):
        pdf = cache + ".pdf"
        fetch(source, pdf)
    try:
        return build(pdf, cache)
    finally:
        if pdf != source and os.path.exists(pdf):
            os.remove(pdf)                      # it holds addresses, which are not needed here


if __name__ == "__main__":
    try:
        print(main(sys.argv[1], sys.argv[2]))
    except Exception as e:  # noqa: BLE001 - one line for the caller instead of a trace
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
