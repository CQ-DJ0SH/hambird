"""The registers of call signs, for a server that recognises the call signs itself: only call signs
in the register count, and it gives the caller's name. Germany ("de"): the Rufzeichenliste of the
Bundesnetzagentur. United States ("us"): the amateur licences of the FCC.

The Bundesnetzagentur publishes the register as a PDF of some 700 pages. It is fetched and read
once into a small text file, one line per call sign: call sign, licence class, name, separated by
tabs. The addresses that the register also holds are not kept, and the PDF is deleted afterwards.
Reading takes a few minutes on a Raspberry Pi and needs the package `pypdf`, so it runs as a
process of its own:

    python -m hambird_server.register <url or file.pdf> <cache.txt>

prints the number of call signs. The format of the cache is that of tmv71-remote's first columns.

The FCC publishes its licences as a zip of pipe-separated tables, the weekly complete dump of the
amateur service: nearly 200 MB, read in seconds and without any package. A third argument "us",
or a source that ends in .zip, reads that one:

    python -m hambird_server.register <url or l_amat.zip> <cache.txt> us
"""
from __future__ import annotations

import os
import re
import sys
import urllib.request

URL = ("https://data.bundesnetzagentur.de/Bundesnetzagentur/SharedDocs/Downloads/DE/Sachgebiete/Telekommunikation/"
       "Unternehmen_Institutionen/Frequenzen/Amateurfunk/Rufzeichenliste/rufzeichenliste_afu.pdf")
MAX_BYTES = 60 * 1024 * 1024
URL_FCC = "https://data.fcc.gov/download/pub/uls/complete/l_amat.zip"
# per region: where it is published, the name of its cache (as in tmv71-remote), what the file starts with
# and the size no register exceeds
SOURCES = {"de": (URL, "rufzeichenliste.txt", b"%PDF-", "a PDF", MAX_BYTES),
           "us": (URL_FCC, "fcc-amateur.txt", b"PK\x03\x04", "a zip archive", 600 * 1024 * 1024)}


def region_of(code: str = "") -> str:
    return code.lower() if (code or "").lower() in SOURCES else "de"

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


def fetch(url: str, dest: str, region: str = "de") -> None:
    if not url.startswith("https://"):
        raise ValueError("the register is fetched over https only")
    _, _, magic, what, limit = SOURCES[region_of(region)]
    # the FCC's server answers 403 to a request without an Accept header
    req = urllib.request.Request(url, headers={"User-Agent": "hambird-server", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        size = 0
        while chunk := r.read(1 << 16):
            size += len(chunk)
            if size > limit:
                raise ValueError("the file is larger than a register can be")
            f.write(chunk)
    with open(dest, "rb") as f:
        if f.read(len(magic)) != magic:
            raise ValueError("what was fetched is not " + what)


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


def name_case(s: str) -> str:
    """The FCC writes everything in capitals: title case, with Mc and the suffixes of names kept."""
    out = []
    for w in (s or "").strip().split():
        if len(w) <= 1 or w in ("II", "III", "IV", "JR", "SR", "USA"):
            out.append(w)
        elif w.startswith("MC") and len(w) > 3:
            out.append("Mc" + w[2:].capitalize())
        else:
            out.append(w.capitalize())
    return " ".join(out)


def build_fcc(zip_path: str, cache: str) -> int:
    """Reads the FCC's dump (l_amat.zip) into the cache. Three of its tables are needed: HD says which
    licences are active (the dump carries the expired and cancelled ones too), AM has the operator class,
    EN the name. They are read line by line: unpacked they are some 500 MB. Addresses are not kept."""
    import zipfile

    def rows(zf, name):
        with zf.open(name) as fh:
            for raw in fh:
                yield raw.decode("latin-1").rstrip("\r\n").split("|")

    live: dict = {}
    with zipfile.ZipFile(zip_path) as zf:
        for f in rows(zf, "HD.dat"):                 # 4 call sign, 5 status of the licence
            if len(f) > 5 and f[5] == "A" and f[4]:
                live[f[4]] = ["", ""]
        for f in rows(zf, "AM.dat"):                 # 5 operator class
            if len(f) > 5 and f[4] in live:
                live[f[4]][0] = f[5]
        for f in rows(zf, "EN.dat"):                 # 7 name of a club, 8 first name, 10 last name
            if len(f) > 10 and f[4] in live:
                live[f[4]][1] = name_case(" ".join(x for x in (f[8], f[10]) if x) or f[7])[:60]
    if len(live) < 1000:
        raise ValueError(f"only {len(live)} call signs found: this is not the register")
    tmp = cache + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for call in sorted(live):
            f.write("\t".join((call, *live[call])) + "\n")
    os.replace(tmp, cache)
    return len(live)


def main(source: str, cache: str, region: str = "") -> int:
    region = region_of(region or ("us" if source.split("?")[0].lower().endswith(".zip") else "de"))
    pdf = source
    if source.startswith("http"):
        pdf = cache + (".zip" if region == "us" else ".pdf")
        fetch(source, pdf, region)
    try:
        return build_fcc(pdf, cache) if region == "us" else build(pdf, cache)
    finally:
        if pdf != source and os.path.exists(pdf):
            os.remove(pdf)                      # it holds addresses, which are not needed here


if __name__ == "__main__":
    try:
        print(main(*sys.argv[1:4]))
    except Exception as e:  # noqa: BLE001 - one line for the caller instead of a trace
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
