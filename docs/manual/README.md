# HamBird manual

The manual as PDF, for users of the app and for operators of a station:

- English: [hambird-manual-en.pdf](hambird-manual-en.pdf)
- German: [hambird-handbuch-de.pdf](hambird-handbuch-de.pdf)

The text is in `manual.en.html` and `manual.de.html`, the layout in `manual.css`. After a change, print both
again:

    pip install pypdf
    python3 build.py

`build.py` needs a Chromium browser (Google Chrome, Chromium or Edge) and prints the version of the Android app
on the cover; `python3 build.py 1.3.0` sets another one. The pictures in `img` are copies of the screenshots in
`app/screenshots` and `server/screenshots` and show made-up stations; copy them again when those change.

The fonts in `fonts` are Barlow and Barlow Semi Condensed by Jeremy Tribby, under the
[SIL Open Font License 1.1](https://openfontlicense.org).
