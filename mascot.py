"""Momo, the TubeScribe logo: a pixel-art monkey with glasses, smoking a joint."""

from __future__ import annotations

# Left half of the face, one string per row; the right half is its mirror image. "." is transparent.
_LEFT_HALF = (
    ".........KKK",
    "........KBBB",
    "......KKBBBB",
    ".....KBBBBBB",
    "....KBBBBBBB",
    "...KBBBBBBBB",
    "...KBBSSSSBB",
    ".KKKBSSSSSSB",
    "KBDKGGGGGGSS",
    "KSsGGddddGGG",
    "KSsKGlLELGSS",
    "KBDKGGGGGGSS",
    ".KKKBSSSSSSS",
    "...KBSSSSSNS",
    "...KBsSSSSSS",
    "...KBsSSMSSS",
    "....KBsSSMMM",
    ".....KBsSSSS",
    "......KKKKKK",
)

# Extra empty columns on the right so the smoke has room to rise.
_RIGHT_PADDING = 4

# (row, column, color key) pixels drawn over the face: the joint and its ember.
_JOINT = (
    (16, 15, "J"), (16, 16, "J"), (16, 17, "j"),
    (15, 18, "J"), (15, 19, "J"), (15, 20, "J"), (15, 21, "j"),
    (15, 22, "O"), (14, 22, "R"),
)

# A frozen smoke wisp, used where the sprite can't move (the app icon).
_STILL_SMOKE = (
    (13, 23, "Z"), (12, 24, "Z"), (11, 24, "Z"),
    (10, 25, "z"), (9, 25, "Z"), (8, 24, "z"),
    (7, 25, "z"), (6, 26, "z"),
)

PALETTE = {
    "K": "#2b1a12",
    "B": "#8a5a3b",
    "D": "#6b4229",
    "d": "#c08a62",
    "S": "#f4cfa6",
    "s": "#d9a77c",
    "G": "#10111c",
    "L": "#c6dbe6",
    "l": "#ffffff",
    "E": "#1a1c2c",
    "N": "#5a3523",
    "M": "#5a3523",
    "J": "#f4f4f4",
    "j": "#c2c3c7",
    "O": "#ef7d57",
    "R": "#ffcd75",
    "Z": "#94b0c2",
    "z": "#566c86",
}


def _mirror(left: str) -> str:
    # The lens shine "l" lands on the outer edge of each lens, which mirroring gives us for free.
    return left + left[::-1] + "." * _RIGHT_PADDING


def sprite_rows(with_smoke: bool = True) -> list[str]:
    rows = [list(_mirror(half)) for half in _LEFT_HALF]
    for row, column, key in (*_JOINT, *(_STILL_SMOKE if with_smoke else ())):
        rows[row][column] = key
    return ["".join(row) for row in rows]


def sprite_svg(scale: int = 1, background: str | None = None, padding: int = 0) -> str:
    """Return the sprite as crisp-edged SVG squares (used for the app icon)."""
    rows = sprite_rows()
    width, height = len(rows[0]) + 2 * padding, len(rows) + 2 * padding
    header = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width * scale}" height="{height * scale}" shape-rendering="crispEdges">'
    )
    parts = [header]
    if background:
        parts.append(f'<rect width="{width}" height="{height}" fill="{background}"/>')
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key != ".":
                parts.append(f'<rect x="{x + padding}" y="{y + padding}" width="1" height="1" fill="{PALETTE[key]}"/>')
    parts.append("</svg>")
    return "".join(parts)
