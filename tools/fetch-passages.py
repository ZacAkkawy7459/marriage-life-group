#!/usr/bin/env python3
"""
fetch-passages.py — Marriage Life Group build step.

Fetches every scripture passage once from Tyndale's NLT API (api.nlt.to) and
bakes the text into sessions.js, replacing the generated PASSAGES block.

Why bake instead of fetch live:
  - the site works with no internet once loaded
  - no API key ever ships to the browser
  - no rate limit to hit mid-session
  - the text never shifts underneath saved highlight offsets

Usage:
  python tools/fetch-passages.py --key YOUR_KEY            # inject into ../sessions.js
  python tools/fetch-passages.py --key YOUR_KEY --print    # print the block only
  NLT_KEY=YOUR_KEY python tools/fetch-passages.py          # key via env var
  python tools/fetch-passages.py --key TEST                # anonymous demo key (limited)

To change which passages a session uses, edit MANIFEST below and re-run.
Get a free non-commercial key at https://api.nlt.to (Account > Register),
or use key=TEST for anonymous access (50 verses/request, 500 requests/day).
"""

import argparse
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from urllib.parse import quote
from urllib.request import urlopen, Request

# (passageId, api-reference, display-label)  — order is preserved in output.
MANIFEST = [
    ("s1-eph-5-25-33",  "Ephesians 5:25-33",     "Ephesians 5:25–33"),
    ("s1-rev-2-4",      "Revelation 2:4",        "Revelation 2:4"),
    ("s2-eph-4-29",     "Ephesians 4:29",        "Ephesians 4:29"),
    ("s2-jas-3-3-5",    "James 3:3-5",           "James 3:3–5"),
    ("s3-1tim-6-6-10",  "1 Timothy 6:6-10",      "1 Timothy 6:6–10"),
    ("s3-matt-6-21",    "Matthew 6:21",          "Matthew 6:21"),
    ("s4-eph-4-26-27",  "Ephesians 4:26-27",     "Ephesians 4:26–27"),
    ("s4-matt-5-23-24", "Matthew 5:23-24",       "Matthew 5:23–24"),
    ("s5-col-3-13",     "Colossians 3:13",       "Colossians 3:13"),
    ("s5-matt-18-21-35","Matthew 18:21-35",      "Matthew 18:21–35"),
    ("s6-mark-6-31",    "Mark 6:31",             "Mark 6:31"),
    ("s6-gen-2-2-3",    "Genesis 2:2-3",         "Genesis 2:2–3"),
    ("s7-john-13-3-15", "John 13:3-15",          "John 13:3–15"),
    ("s7-phil-2-3-4",   "Philippians 2:3-4",     "Philippians 2:3–4"),
    ("s8-matt-18-19-20","Matthew 18:19-20",      "Matthew 18:19–20"),
    ("s8-col-3-16",     "Colossians 3:16",       "Colossians 3:16"),
    ("s9-gen-2-24",     "Genesis 2:24",          "Genesis 2:24"),
    ("s9-exod-20-12",   "Exodus 20:12",          "Exodus 20:12"),
    ("s10-song-2-10-13","Song of Songs 2:10-13", "Song of Songs 2:10–13"),
    ("s10-prov-5-18-19","Proverbs 5:18-19",      "Proverbs 5:18–19"),
    ("s11-eccl-3-1-8",  "Ecclesiastes 3:1-8",    "Ecclesiastes 3:1–8"),
    ("s11-rom-5-3-5",   "Romans 5:3-5",          "Romans 5:3–5"),
    ("s11-2cor-1-3-4",  "2 Corinthians 1:3-4",   "2 Corinthians 1:3–4"),
    ("s12-josh-24-15",  "Joshua 24:15",          "Joshua 24:15"),
    ("s12-matt-5-14-16","Matthew 5:14-16",       "Matthew 5:14–16"),
]

API = "https://api.nlt.to/api/passages"
START_MARK = "/* ===== PASSAGES:GENERATED:START"
END_MARK = "/* ===== PASSAGES:GENERATED:END"


class VerseParser(HTMLParser):
    """Pull clean verse text out of the API's HTML.

    Drops footnotes (span.tn), footnote markers (a.a-tn) and the printed verse
    number (span.vn — we read the number from the verse_export attribute).
    Inserts a newline before each poetic line (<p class="poetN">) so poetry
    keeps its shape.
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.verses = []       # [{vn:int, text:str}]
        self.cur = None        # text accumulator for the current verse
        self.cur_vn = None
        self.stack = []        # [(tag, skip_bool)]

    def _skipping(self):
        return any(skip for _, skip in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if tag == "verse_export":
            self.cur = []
            try:
                self.cur_vn = int(a.get("vn"))
            except (TypeError, ValueError):
                self.cur_vn = a.get("vn")
            self.stack.append((tag, False))
            return
        # Poetry line break: newline before a poetic paragraph that isn't the first text.
        if tag == "p" and any(c.startswith("poet") for c in classes):
            if self.cur is not None and "".join(self.cur).strip():
                self.cur.append("\n")
        if tag == "br" and self.cur is not None and not self._skipping():
            self.cur.append("\n")
        # Skip footnotes (span.tn), footnote markers (a.a-tn), the printed verse
        # number (span.vn), and any heading — chapter numbers (h2.chapter-number)
        # and section subheads (h3.subhead) sit inside the first verse_export.
        skip = (
            (tag == "span" and ("tn" in classes or "vn" in classes))
            or (tag == "a" and "a-tn" in classes)
            or tag in ("h1", "h2", "h3", "h4", "h5", "h6")
        )
        self.stack.append((tag, skip))

    def handle_endtag(self, tag):
        while self.stack:
            t, _ = self.stack.pop()
            if t == tag:
                break
        if tag == "verse_export":
            self.verses.append({"vn": self.cur_vn, "text": "".join(self.cur or [])})
            self.cur = None
            self.cur_vn = None

    def handle_data(self, data):
        if self.cur is not None and not self._skipping():
            self.cur.append(data)


def normalize(text):
    # Collapse runs of spaces/tabs but keep intentional newlines (poetry).
    text = text.replace("\r", "")
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def fetch(ref, key, version="NLT"):
    url = f"{API}?ref={quote(ref)}&version={version}&key={quote(key)}"
    req = Request(url, headers={"User-Agent": "MLG-build/1.0"})
    with urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def build_passage(pid, ref, label, key):
    html = fetch(ref, key)
    if "bibletext" not in html:
        raise RuntimeError(f"{pid} ({ref}): unexpected response — {html[:200]!r}")
    p = VerseParser()
    p.feed(html)
    if not p.verses:
        raise RuntimeError(f"{pid} ({ref}): no verses parsed")
    plain_parts = []
    verses = []
    offset = 0
    for i, v in enumerate(p.verses):
        t = normalize(v["text"])
        if not t:
            continue
        start = offset
        plain_parts.append(t)
        offset += len(t)
        verses.append({"vn": v["vn"], "start": start, "end": offset})
        if i < len(p.verses) - 1:
            plain_parts.append(" ")
            offset += 1
    plain = "".join(plain_parts).rstrip()
    # Trim any verse span that ran past the rstrip.
    for v in verses:
        v["end"] = min(v["end"], len(plain))
    return {"ref": ref, "label": label, "verses": verses, "plain": plain}


def render_block(passages):
    body = json.dumps(passages, ensure_ascii=False, indent=2)
    return (
        "/* ===== PASSAGES:GENERATED:START — do not edit by hand; "
        "run tools/fetch-passages.py ===== */\n"
        "const PASSAGES = " + body + ";\n"
        "/* ===== PASSAGES:GENERATED:END ===== */"
    )


def inject(sessions_path, block):
    with open(sessions_path, "r", encoding="utf-8") as f:
        src = f.read()
    s = src.find(START_MARK)
    e = src.find(END_MARK)
    if s == -1 or e == -1:
        raise RuntimeError("Could not find PASSAGES:GENERATED markers in " + sessions_path)
    e = src.find("*/", e) + 2
    new = src[:s] + block + src[e:]
    with open(sessions_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default=os.environ.get("NLT_KEY", "TEST"))
    ap.add_argument("--out", default=None, help="path to sessions.js")
    ap.add_argument("--print", dest="do_print", action="store_true")
    ap.add_argument("--only", default=None, help="comma-separated passage ids (debug)")
    args = ap.parse_args()

    only = set(args.only.split(",")) if args.only else None
    passages = {}
    for pid, ref, label in MANIFEST:
        if only and pid not in only:
            continue
        for attempt in range(3):
            try:
                passages[pid] = build_passage(pid, ref, label, args.key)
                sys.stderr.write(f"  ok  {pid:20s} {ref}\n")
                break
            except Exception as ex:  # noqa: BLE001
                if attempt == 2:
                    sys.stderr.write(f"FAIL  {pid:20s} {ref}: {ex}\n")
                    raise
                time.sleep(1.5)
        time.sleep(0.2)  # be polite to the API

    block = render_block(passages)
    if args.do_print:
        print(block)
        return
    out = args.out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sessions.js")
    inject(out, block)
    sys.stderr.write(f"\nInjected {len(passages)} passages into {out}\n")


if __name__ == "__main__":
    main()
