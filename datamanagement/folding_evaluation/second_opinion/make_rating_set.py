#!/usr/bin/env python3
"""Make a blinded, randomised set of end images for a second rater.

Writes, into the output folder:
  upload/NN_CODE.jpg  images to upload to a Google Drive folder. NN is the
                      page order in the form, CODE a random 4-character code.
                      Nothing in the file reveals model, formation or trial.
  key.csv             code -> trial mapping. KEEP THIS PRIVATE: do not
                      upload it or send it to the rater.

A few images are repeated under a new code (default 3) so the rater's
self-consistency can be checked.

Usage (from the repo root):
    python3 datamanagement/folding_evaluation/second_opinion/make_rating_set.py
"""

import argparse
import csv
import random
import re
import secrets
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
DEFAULT_IMAGES = HERE.parent / "pictures from result"
DEFAULT_OUT = HERE / "output"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
NAME_RE = re.compile(r"(?P<model>\w+?)_F(?P<form>\d+)_trial(?P<trial>\d+)_end\.png")


def new_code(used):
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
        if code not in used:
            used.add(code)
            return code


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--images", default=str(DEFAULT_IMAGES), help="folder with *_trialNN_end.png images")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="output folder")
    ap.add_argument("--repeats", type=int, default=3, help="images shown twice for a consistency check (default 3)")
    ap.add_argument("--width", type=int, default=1280, help="image width in pixels (default 1280)")
    ap.add_argument("--force", action="store_true", help="overwrite an existing output folder (makes a NEW key)")
    args = ap.parse_args()

    out = Path(args.out)
    upload = out / "upload"
    key_path = out / "key.csv"
    if key_path.exists() and not args.force:
        sys.exit(f"{key_path} already exists. Responses collected with it would no longer match a new key. "
                 "Use --force only if no one has rated the old set.")

    trials = []
    for p in sorted(Path(args.images).glob("*_end.png")):
        m = NAME_RE.fullmatch(p.name)
        if m:
            trials.append(dict(path=p, model=m["model"], formation=int(m["form"]), trial=int(m["trial"])))
    if not trials:
        sys.exit(f"No *_trialNN_end.png images found in {args.images}")

    rng = random.SystemRandom()
    used = set()
    items = [dict(t, code=new_code(used), repeat_of="") for t in trials]
    rng.shuffle(items)

    # Insert repeats at least 8 positions away from their original.
    for orig in rng.sample(items[:], min(args.repeats, len(items))):
        rep = dict(orig, code=new_code(used), repeat_of=orig["code"])
        i = items.index(orig)
        choices = [j for j in range(len(items) + 1) if abs(j - i) >= 8] or [len(items)]
        items.insert(rng.choice(choices), rep)

    if upload.exists():
        for f in upload.glob("*.jpg"):
            f.unlink()
    upload.mkdir(parents=True, exist_ok=True)

    rows = []
    for n, it in enumerate(items, start=1):
        name = f"{n:02d}_{it['code']}.jpg"
        im = Image.open(it["path"]).convert("RGB")
        if im.width > args.width:
            im = im.resize((args.width, round(im.height * args.width / im.width)), Image.LANCZOS)
        im.save(upload / name, "JPEG", quality=85)  # no metadata is written
        rows.append([n, it["code"], it["model"], it["formation"], it["trial"], it["repeat_of"], it["path"].name])

    with open(key_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["order", "code", "model", "formation", "trial", "repeat_of", "source_image"])
        w.writerows(rows)

    print(f"{len(items)} images ({len(trials)} trials + {len(items) - len(trials)} repeats) written to {upload}")
    print(f"Private key: {key_path}  (do not share)")


if __name__ == "__main__":
    main()
