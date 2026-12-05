import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import smoke


def run(frames: int, seed: int = 1) -> list[list[smoke.Puff]]:
    rng = random.Random(seed)
    puffs: list[smoke.Puff] = []
    history = []
    for frame in range(frames):
        puffs = smoke.step(puffs, frame, rng)
        history.append(puffs)
    return history


def test_ember_flares_only_while_inhaling():
    assert smoke.ember_pixels(0) != smoke.ember_pixels(50)
    assert smoke.ember_pixels(50) == smoke.EMBER_IDLE
    assert smoke.ember_pixels(smoke.CYCLE_FRAMES) == smoke.ember_pixels(0)


def test_exhale_makes_a_bigger_cloud_than_the_idle_wisp():
    history = run(smoke.CYCLE_FRAMES)
    during_exhale = len(history[smoke.EXHALE_FRAMES.stop - 1])
    idle = len(history[smoke.CYCLE_FRAMES - 1])
    assert during_exhale > 2 * idle > 0


def test_smoke_rises_and_dies():
    history = run(200)
    assert all(p.age < p.life for frame in history for p in frame)
    assert all(len(frame) <= smoke.MAX_PUFFS for frame in history)
    wisp = smoke._wisp(random.Random(3))
    later = smoke._move(smoke._move(wisp))
    assert later.y < wisp.y


def test_pixels_snap_to_grid_and_clip():
    puffs = [
        smoke.Puff(x=2.4, y=3.6, rise=0, drift=0, phase=0, age=0, life=10),
        smoke.Puff(x=-5, y=1, rise=0, drift=0, phase=0, age=0, life=10),
        smoke.Puff(x=1, y=1, rise=0, drift=0, phase=0, age=10, life=10),
    ]
    assert smoke.pixels(puffs, width=10, height=10) == {(2, 4): smoke.SMOKE_SHADES[0][1]}


def test_animation_is_deterministic_for_a_seed():
    assert run(60, seed=7)[-1] == run(60, seed=7)[-1]
