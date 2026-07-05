#!/usr/bin/env python3
"""Render a handwriting arrangement CSV into a picture of what the robot will draw.

Point it at a set_##_trajectory.csv (or a folder of them) and it writes a PNG with
every letter laid out in the grid, each one boxed and labeled, so you can check the
dataset before sending it. It draws the strokes straight from the CSV -- no robot,
no calibration.

    python preview.py example/set_01_trajectory.csv
    python preview.py path/to/arrangements/            # every set -> a PNG each

Needs Pillow (pip install -r requirements.txt). numpy is only used for .npy input.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _down(v) -> bool:
    """True while the pen is on the board. Tolerant of '1' / '1.0' / 'true'."""
    try:
        return float(v) > 0.5
    except (TypeError, ValueError):
        return str(v).strip().lower() in ("1", "true", "yes")


def load_csv(path: Path):
    """Read a set_##_trajectory.csv into [{idx, char, strokes}] in reading order.
    Points are grouped by cell_idx (one cell = one letter) and split into strokes on
    every pen-up. Each stroke is a list of (x, y) in grid units."""
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"empty CSV: {path}")

    cells, cur_key, grp = [], object(), None
    for r in rows:
        if r.get("cell_idx") != cur_key:
            cur_key = r.get("cell_idx")
            grp = {"idx": r.get("cell_idx"), "char": (r.get("char") or ""), "rows": []}
            cells.append(grp)
        grp["rows"].append(r)

    for c in cells:
        strokes, pts = [], []
        for r in c["rows"]:
            if _down(r.get("pen_down")):
                pts.append((float(r["x"]), float(r["y"])))
            elif pts:                          # a pen-up ends the current stroke
                strokes.append(pts); pts = []
        if pts:
            strokes.append(pts)
        c["strokes"] = strokes
        del c["rows"]
    return cells


def load_npy(path: Path):
    """Geometry-only fallback for a .npy ([x, y, pen_down, pen_up, end_of_char]).
    No char labels -- letters are split on the end_of_char flag."""
    import numpy as np
    a = np.load(path)
    if a.ndim != 2 or a.shape[1] < 3:
        raise ValueError(f"unexpected .npy shape {a.shape}; expected (N, >=3)")
    cells, strokes, pts, idx = [], [], [], 0
    for row in a:
        x, y, pen = float(row[0]), float(row[1]), row[2] > 0.5
        eoc = row[4] > 0.5 if a.shape[1] > 4 else False
        if pen:
            pts.append((x, y))
        elif pts:
            strokes.append(pts); pts = []
        if eoc and (pts or strokes):
            if pts:
                strokes.append(pts); pts = []
            cells.append({"idx": idx, "char": "", "strokes": strokes})
            idx += 1; strokes = []
    if pts:
        strokes.append(pts)
    if strokes:
        cells.append({"idx": idx, "char": "", "strokes": strokes})
    return cells


def render(cells, title: str, out: Path, px: int = 1600) -> None:
    pts = [p for c in cells for s in c["strokes"] for p in s]
    if not pts:
        print(f"  nothing to draw in {title}")
        return
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    gx0, gx1, gy0, gy1 = min(xs), max(xs), min(ys), max(ys)
    pad = 0.06 * max(gx1 - gx0, 1e-6)                        # whitespace inside the board frame
    bx0, by0, bx1, by1 = gx0 - pad, gy0 - pad, gx1 + pad, gy1 + pad

    M, TITLE = 40, 34                                        # pixel margin, title strip
    scale = (px - 2 * M) / max(bx1 - bx0, 1e-6)
    W = px
    H = int(round((by1 - by0) * scale)) + 2 * M + TITLE

    def P(pt):                                              # grid units -> pixels (y is DOWN)
        return (M + (pt[0] - bx0) * scale, M + TITLE + (pt[1] - by0) * scale)

    img = Image.new("RGB", (W, H), (245, 245, 245))
    dr = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 15)
        title_font = ImageFont.truetype("DejaVuSans.ttf", 17)
    except Exception:                                       # noqa: BLE001 - default font is fine
        font = title_font = ImageFont.load_default()

    dr.text((M, 9), title, fill=(60, 60, 60), font=title_font)
    dr.rectangle([P((bx0, by0)), P((bx1, by1))], fill=(255, 255, 255),   # board
                 outline=(150, 150, 150), width=2)
    ins = 0.028 * (bx1 - bx0)                                            # writing margin
    dr.rectangle([P((bx0 + ins, by0 + ins)), P((bx1 - ins, by1 - ins))],
                 outline=(216, 216, 216), width=1)

    for c in cells:                                         # a box + "idx:char" per letter
        cp = [p for s in c["strokes"] for p in s]
        if not cp:
            continue
        cx0 = min(p[0] for p in cp); cx1 = max(p[0] for p in cp)
        cy0 = min(p[1] for p in cp); cy1 = max(p[1] for p in cp)
        q = 6
        dr.rectangle([P((cx0 - q, cy0 - q)), P((cx1 + q, cy1 + q))],
                     outline=(150, 180, 230), width=1)
        lx, ly = P((cx0 - q, cy0 - q))
        label = f"{c['idx']}:{c['char']}" if c["char"] else str(c["idx"])
        dr.text((lx, ly - 17), label, fill=(70, 120, 200), font=font)

    line_w = min(max(int(round((gx1 - gx0) / 700)), 2), 5)  # rough marker width
    for c in cells:                                         # the ink
        for s in c["strokes"]:
            if len(s) == 1:
                x, y = P(s[0]); r = line_w
                dr.ellipse([x - r, y - r, x + r, y + r], fill=(0, 0, 0))
            else:
                dr.line([P(p) for p in s], fill=(0, 0, 0), width=line_w, joint="curve")

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    n_letters = sum(1 for c in cells if c["strokes"])
    print(f"  {n_letters} letters -> {out}")


def preview_one(path: Path, out: Path, px: int) -> None:
    cells = load_npy(path) if path.suffix == ".npy" else load_csv(path)
    title = f"{path.name}   |   {sum(1 for c in cells if c['strokes'])} letters"
    render(cells, title, out, px=px)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Preview what the robot will write from an arrangement CSV.")
    ap.add_argument("input", help="a set_##_trajectory.csv (or .npy), or a folder of them")
    ap.add_argument("--out", default=None,
                    help="output PNG (single file) or folder (directory input); "
                         "defaults to next to the input")
    ap.add_argument("--px", type=int, default=1600, help="output width in pixels (default 1600)")
    args = ap.parse_args()

    inp = Path(args.input)
    if not inp.exists():
        print(f"not found: {inp}")
        return 1

    if inp.is_dir():
        files = sorted(f for f in inp.glob("set_*_trajectory.csv")
                       if not f.name.startswith("._"))
        if not files:
            print(f"no set_*_trajectory.csv files in {inp}")
            return 1
        outdir = Path(args.out) if args.out else inp / "previews"
        print(f"rendering {len(files)} sets into {outdir}/")
        for f in files:
            preview_one(f, outdir / (f.stem + ".png"), args.px)
        return 0

    out = Path(args.out) if args.out else inp.with_suffix(".png")
    preview_one(inp, out, args.px)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
