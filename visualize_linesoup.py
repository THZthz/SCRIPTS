#!/usr/bin/env python3
"""
Visualize line segments from your hex dump.

Each group = 6 u32:
  u0,u1: kept as u32 (ignored for drawing, but available for labeling if desired)
  u2..u5: float32 => (x0,y0,x1,y1)

We draw a segment from p0 -> p1 and mark direction with an arrow.

Usage:
  1) Put your dump text in a file, e.g. rust.txt or cpp.txt
  2) Run:
       python visualize_segments.py rust.txt
     or:
       python visualize_segments.py rust.txt --swap-y   (if your Y axis is inverted)
       python visualize_segments.py rust.txt --label
"""

import argparse
import re
import struct
from dataclasses import dataclass
from typing import List, Tuple

import matplotlib.pyplot as plt


HEX_RE = re.compile(r"0x[0-9a-fA-F]{8}")


@dataclass(frozen=True)
class Group:
    a: int
    b: int
    p0: Tuple[float, float]
    p1: Tuple[float, float]


def u32_to_f32(u: int) -> float:
    # Your dumps show 0x43F00000 etc, which are standard IEEE-754 float32 bit-patterns.
    # Interpreting as little-endian bytes:
    return struct.unpack("<f", struct.pack("<I", u & 0xFFFFFFFF))[0]


def parse_dump(text: str) -> List[Group]:
    hexes = HEX_RE.findall(text)
    u32s = [int(h, 16) for h in hexes]

    if len(u32s) % 6 != 0:
        raise ValueError(f"Expected u32 count multiple of 6; got {len(u32s)}")

    groups: List[Group] = []
    for i in range(0, len(u32s), 6):
        a = u32s[i + 0]
        b = u32s[i + 1]
        x0 = u32_to_f32(u32s[i + 2])
        y0 = u32_to_f32(u32s[i + 3])
        x1 = u32_to_f32(u32s[i + 4])
        y1 = u32_to_f32(u32s[i + 5])
        groups.append(Group(a=a, b=b, p0=(x0, y0), p1=(x1, y1)))
    return groups


def visualize(
    groups: List[Group],
    swap_y: bool = False,
    label: bool = False,
    arrow_every: int = 1,
    title: str = "Segments",
) -> None:
    fig, ax = plt.subplots(figsize=(8, 8))

    xs, ys = [], []
    for idx, g in enumerate(groups):
        (x0, y0) = g.p0
        (x1, y1) = g.p1
        if swap_y:
            y0, y1 = -y0, -y1

        xs.extend([x0, x1])
        ys.extend([y0, y1])

        # Draw line
        ax.plot([x0, x1], [y0, y1], linewidth=1.5, alpha=0.9)

        # Direction marker (arrow) from p0 -> p1
        if arrow_every > 0 and (idx % arrow_every == 0):
            dx, dy = (x1 - x0), (y1 - y0)
            ax.arrow(
                x0,
                y0,
                dx,
                dy,
                length_includes_head=True,
                head_width=0.8,
                head_length=1.2,
                linewidth=0,
                alpha=0.65,
            )

        # Optional labels
        if label:
            mx, my = (x0 + x1) * 0.5, (y0 + y1) * 0.5
            ax.text(mx, my, str(idx), fontsize=8)

    ax.set_title(title)
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, linewidth=0.5, alpha=0.4)

    # Add a little padding around extents
    if xs and ys:
        pad_x = (max(xs) - min(xs)) * 0.05 or 1.0
        pad_y = (max(ys) - min(ys)) * 0.05 or 1.0
        ax.set_xlim(min(xs) - pad_x, max(xs) + pad_x)
        ax.set_ylim(min(ys) - pad_y, max(ys) + pad_y)

    plt.show()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "file", help="Text file containing the dump (Rust: ... or C++: ...)"
    )
    ap.add_argument(
        "--section",
        choices=["rust", "cpp", "all"],
        default="all",
        help="If the file contains both 'Rust:' and 'C++:' sections, choose which to plot.",
    )
    ap.add_argument(
        "--swap-y",
        action="store_true",
        help="Invert Y (useful for screen-space coordinates).",
    )
    ap.add_argument(
        "--label", action="store_true", help="Label segments with group index."
    )
    ap.add_argument(
        "--arrow-every",
        type=int,
        default=1,
        help="Draw an arrow on every Nth segment (default 1).",
    )
    args = ap.parse_args()

    text = open(args.file, "r", encoding="utf-8").read()

    # If your file contains both blocks, optionally split by headings.
    if args.section != "all":
        m_r = re.search(r"\bRust:\s*", text)
        m_c = re.search(r"\bC\+\+:\s*", text)

        if not (m_r and m_c):
            # No split headings found; just parse whole file.
            groups = parse_dump(text)
            visualize(
                groups,
                swap_y=args.swap_y,
                label=args.label,
                arrow_every=args.arrow_every,
                title=args.file,
            )
            return

        rust_text = text[m_r.end() : m_c.start()]
        cpp_text = text[m_c.end() :]

        section_text = rust_text if args.section == "rust" else cpp_text
        groups = parse_dump(section_text)
        visualize(
            groups,
            swap_y=args.swap_y,
            label=args.label,
            arrow_every=args.arrow_every,
            title=f"{args.file} ({args.section})",
        )
    else:
        groups = parse_dump(text)
        visualize(
            groups,
            swap_y=args.swap_y,
            label=args.label,
            arrow_every=args.arrow_every,
            title=args.file,
        )


if __name__ == "__main__":
    main()
