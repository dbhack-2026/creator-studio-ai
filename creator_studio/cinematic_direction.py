"""Bounded, narration-timed camera and lighting tracks for trusted 3D scenes.

No Blender dependency, user-provided transforms, or external assets. Angles
are offsets from the authored camera and scale is relative to its framing.
"""
from bisect import bisect_right
from math import isfinite

# (yaw radians, orthographic multiplier, key, fill, rim multipliers)
ESTABLISH = (-.24, 1.14, 1.0, 1.12, .87)
FOLLOW = (.02, 1.04, 1.12, .92, 1.10)
RESOLVE = (.25, 1.0, 1.0, 1.0, 1.16)
SETTLE = (.30, 1.0, 1.0, 1.0, 1.0)


def reveal_pose(starts, duration, time):
    """Return a continuous shot pose at an estimated narration beat.

    Two-stage shots establish then resolve; three-stage shots establish,
    follow, resolve. A short final settle completes at the end of the shot.
    Smoothstep per interval stops sudden angle or light changes at beats.
    """
    if (len(starts) not in (2, 3) or starts[0] != 0
            or not all(isfinite(x) for x in (*starts, duration, time))
            or not all(a < b for a, b in zip(starts, starts[1:]))
            or starts[-1] >= duration):
        raise ValueError("Invalid cinematic narration timing")
    knots = (*starts, duration)
    poses = (ESTABLISH, RESOLVE, SETTLE) if len(starts) == 2 else (
        ESTABLISH, FOLLOW, RESOLVE, SETTLE)
    t = max(0., min(duration, time))
    k = min(len(knots)-2, bisect_right(knots, t)-1)
    f = (t-knots[k])/(knots[k+1]-knots[k])
    f = f*f*(3.-2.*f)
    return tuple(a+(b-a)*f for a,b in zip(poses[k],poses[k+1]))
