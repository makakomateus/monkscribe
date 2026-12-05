"""Momo's smoking animation as pure frame-by-frame logic (no drawing, so it can be tested).

Coordinates are sprite pixels: x grows to the right, y grows downward.
One loop: the ember flares while he takes a hit, then he exhales a cloud from his mouth.
A thin wisp rises from the ember the rest of the time.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace

FRAME_MS = 100
CYCLE_FRAMES = 90
INHALE_FRAMES = range(12)
EXHALE_FRAMES = range(18, 32)

EMBER = (22, 14)  # topmost ember pixel
MOUTH = (14, 16)  # left corner of where the exhale starts
WISP_EVERY = 3
EXHALE_PER_FRAME = 3
MAX_PUFFS = 160

EMBER_IDLE = {(22, 15): "#ef7d57", (22, 14): "#ffcd75"}
EMBER_HIT = {(22, 15): "#ffcd75", (22, 14): "#fff4d6", (23, 15): "#ef7d57", (23, 14): "#b13e53"}

# Smoke fades from light to dark grey-blue as it ages, then disappears.
SMOKE_SHADES = ((0.35, "#c2d3de"), (0.65, "#94b0c2"), (0.9, "#566c86"), (1.0, "#3b4560"))


@dataclass(frozen=True)
class Puff:
    x: float
    y: float
    rise: float
    drift: float
    phase: float
    age: int
    life: int


def is_inhaling(frame: int) -> bool:
    return frame % CYCLE_FRAMES in INHALE_FRAMES


def is_exhaling(frame: int) -> bool:
    return frame % CYCLE_FRAMES in EXHALE_FRAMES


def ember_pixels(frame: int) -> dict[tuple[int, int], str]:
    """Ember colors for this frame; it flickers bright while he inhales."""
    if is_inhaling(frame) and frame % 2 == 0:
        return dict(EMBER_HIT)
    if is_inhaling(frame):
        return {**EMBER_HIT, (23, 14): "#ef7d57"}
    return dict(EMBER_IDLE)


def shade(puff: Puff) -> str | None:
    progress = puff.age / puff.life
    for limit, color in SMOKE_SHADES:
        if progress < limit:
            return color
    return None


def _move(puff: Puff) -> Puff:
    wobble = math.sin((puff.age + puff.phase) * 0.45) * 0.3
    return replace(puff, x=puff.x + puff.drift + wobble, y=puff.y - puff.rise, age=puff.age + 1)


def _wisp(rng: random.Random) -> Puff:
    return Puff(
        x=EMBER[0] + rng.uniform(-0.3, 0.3),
        y=EMBER[1] - 1,
        rise=rng.uniform(0.3, 0.45),
        drift=rng.uniform(0.0, 0.12),
        phase=rng.uniform(0, math.tau),
        age=0,
        life=rng.randint(24, 34),
    )


def _exhaled(rng: random.Random) -> Puff:
    return Puff(
        x=MOUTH[0] + rng.uniform(1.0, 4.0),
        y=MOUTH[1] + rng.uniform(-0.5, 1.0),
        rise=rng.uniform(0.25, 0.55),
        drift=rng.uniform(0.35, 0.7),
        phase=rng.uniform(0, math.tau),
        age=0,
        life=rng.randint(22, 34),
    )


def step(puffs: list[Puff], frame: int, rng: random.Random) -> list[Puff]:
    """Advance the smoke one frame: age and move every puff, drop dead ones, spawn new ones."""
    moved = [_move(p) for p in puffs if p.age + 1 < p.life]
    if is_exhaling(frame):
        moved += [_exhaled(rng) for _ in range(EXHALE_PER_FRAME)]
    elif not is_inhaling(frame) and frame % WISP_EVERY == 0:
        moved.append(_wisp(rng))
    return moved[-MAX_PUFFS:]


def pixels(puffs: list[Puff], width: int, height: int, top: int = 0) -> dict[tuple[int, int], str]:
    """Snap puffs to the pixel grid; younger (lighter) smoke wins where two overlap.

    `top` is how many extra rows above the sprite (negative y) the canvas has room for.
    """
    result: dict[tuple[int, int], str] = {}
    for puff in sorted(puffs, key=lambda p: p.age, reverse=True):
        color = shade(puff)
        x, y = round(puff.x), round(puff.y)
        if color and 0 <= x < width and -top <= y < height:
            result[(x, y)] = color
    return result
