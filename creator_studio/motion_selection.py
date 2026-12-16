"""Bounded pre-edit clip comparison. Ranking is a residual-motion proxy only."""
import time
from .frame_motion import sample_shot


class MotionSelectionBudget:
    def __init__(self, enabled):
        self.enabled=enabled
        self.remaining_seconds=24.0
        self.remaining_probes=16
        self.remaining_extra_downloads=4
        self.remaining_extra_intervals=4

    def available(self):
        return self.enabled and self.remaining_seconds>0 and self.remaining_probes>0

    def reserve_alternative(self):
        if not self.available() or self.remaining_extra_downloads<=0:
            return False
        self.remaining_extra_downloads-=1
        return True

    def reserve_interval(self):
        # Share the existing motion probe/time envelope; additionally cap
        # expensive three-frame semantic verification of alternate intervals.
        if not self.available() or self.remaining_extra_intervals <= 0:
            return False
        self.remaining_extra_intervals -= 1
        return True

    def assess(self, path, clip_seconds, edit_seconds, size, *, start_seconds=0.0):
        if not self.available():
            return {"status":"not_sampled_budget_or_policy","candidate_fraction":None}
        self.remaining_probes-=1
        start=time.monotonic()
        try:
            evidence=sample_shot(path,start_seconds,min(clip_seconds-start_seconds,edit_seconds),
                                 deadline=start+min(5.,self.remaining_seconds),output_size=size)
        finally:
            self.remaining_seconds=max(0.,self.remaining_seconds-(time.monotonic()-start))
        # Do not credit unobserved loop repetitions or unmeasured time.
        fraction=(round(min(1.,evidence["candidate_seconds"]/edit_seconds),4)
                  if evidence["status"]=="sampled" else None)
        return {"status":evidence["status"],"candidate_fraction":fraction,
                "sample_count":evidence.get("sample_count",0),
                "method":"source_interval_output_crop_localized_residual",
                "purposeful_motion_verified":False,"source_start_seconds":start_seconds}


def select_verified_interval(path, clip_seconds, edit_seconds, size, budget, verify_at, *, allow_alternates):
    """Find a fully verified edit interval without accepting an unchecked seek.

    Verify the legacy start first. At most two other non-looping windows per
    clip, four per render, under the existing cumulative probe budget.
    Ranking never overrides a failed semantic gate. A short clip may retain
    legacy start-zero behavior, but is never shifted into its own loop.
    """
    best = None
    # Finally leave one output frame of safety for seek/rounding.
    last = round(max(0., clip_seconds - edit_seconds - .05), 3)
    starts = [0.]
    if allow_alternates and last >= .75:
        starts.extend(sorted(set([round(last / 2, 3), last]), reverse=True))
    attempts = []
    for offset in starts:
        if offset and not budget.reserve_interval():
            break
        evidence = verify_at(offset)
        accepted = evidence.get("accepted") is True
        attempts.append({"start_seconds": offset, "accepted": accepted, "semantic": evidence})
        if not accepted:
            continue
        motion = budget.assess(path, clip_seconds, edit_seconds, size, start_seconds=offset)
        score = motion.get("candidate_fraction")
        attempts[-1]["motion_candidate_fraction"] = score
        if best is None or (score is not None and score > (best[2].get("candidate_fraction") or 0)):
            best = (offset, evidence, motion)
        if score is not None and score >= .60:
            break
    return best, attempts
