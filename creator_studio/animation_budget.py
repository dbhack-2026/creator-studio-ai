"""Allocate a fixed draft frame budget to narration-matched original assets."""
import math
import re

FPS = 12
MIN_FRAMES = 18
MAX_FRAMES = 48
TOTAL_FRAMES = 96


def allocate_frames(seconds_by_asset):
    """Reserve minimum coverage, then allocate frames to greatest unmet duration.

    The number of source frames, not declared edit seconds, controls CPU cost.
    Unmatched assets should use the neutral two-second estimate.
    """
    if not 1 <= len(seconds_by_asset) <= 4:
        raise ValueError("Invalid animation batch size")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or
           not math.isfinite(v) or not 0 < v <= 60 for v in seconds_by_asset.values()):
        raise ValueError("Invalid target duration")
    target = {k: min(MAX_FRAMES, max(MIN_FRAMES, round(v*FPS)))
              for k, v in seconds_by_asset.items()}
    budget = min(TOTAL_FRAMES, len(target)*24)
    allocation = dict.fromkeys(target, MIN_FRAMES)
    while sum(allocation.values()) < budget:
        # Allocate on proportional shortfall; stable tie-breaking follows input order.
        key = max(target, key=lambda k: ((target[k]-allocation[k])/target[k]
                                         if allocation[k] < MAX_FRAMES else -math.inf))
        if allocation[key] >= MAX_FRAMES:
            break
        allocation[key] += 1
    return allocation


def plan_from_narration(assets, rows):
    """Exact subject-token matching; no keyword-only substitutions or topic defaults.

    The input is an authored asset ID -> subject mapping and narrative triples.
    Word rate is a provisional estimate, not measured speech timing.
    """
    def tokens(value):
        return set(re.findall(r"[a-z0-9]+", value.lower()))
    estimates = {}
    for key, subject in assets.items():
        tags = tokens(subject)
        matched = [max(1.5, min(6., len(narration.split())/2.5))
                   for _, narration, query in rows if tokens(query) and tokens(query) <= tags]
        estimates[key] = max(matched, default=2.)
    return allocate_frames(estimates)
