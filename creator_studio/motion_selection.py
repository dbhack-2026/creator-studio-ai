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

    def assess(self, path, clip_seconds, edit_seconds, size, *, start_seconds=0.0, crop_anchor=.5):
        if not self.available():
            return {"status":"not_sampled_budget_or_policy","candidate_fraction":None}
        self.remaining_probes-=1
        start=time.monotonic()
        try:
            evidence=sample_shot(path,start_seconds,min(clip_seconds-start_seconds,edit_seconds),
                                 deadline=start+min(5.,self.remaining_seconds),output_size=size,crop_anchor=crop_anchor)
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



def select_verified_reframe(path, clip_seconds, edit_seconds, size, budget, verify_at):
    """Three fixed compositions at most, sharing the existing temporal budget.

    The opening center remains the default. Only a missing visual subject (not
    narration mismatch alone) authorizes trying two lateral crops at the same
    timestamp. No threshold or full-narration change. Otherwise retain the
    original temporal search. A crop is fixed across all frames of the edit.
    """
    opening=verify_at(0., .5)
    frames=opening.get("frames",[])
    missing_subject=(opening.get("accepted") is not True and len(frames)==3 and
                     all(f.get("method")=="clip_cosine" and f.get("accepted") is False
                         and isinstance(f.get("score"),(int,float)) and f["score"]<f.get("threshold",.24)
                         for f in frames))
    if not missing_subject or clip_seconds<edit_seconds:
        return select_verified_interval(path,clip_seconds,edit_seconds,size,budget,
                                        lambda t: opening if t==0. else verify_at(t,.5),allow_alternates=True)
    attempts=[{"start_seconds":0.,"crop_anchor":.5,"accepted":False,"semantic":opening}]
    best=None
    for anchor in (0.,1.):
        if not budget.reserve_interval():
            break
        evidence=verify_at(0.,anchor)
        accepted=evidence.get("accepted") is True
        attempt={"start_seconds":0.,"crop_anchor":anchor,"accepted":accepted,"semantic":evidence}
        attempts.append(attempt)
        if not accepted:
            continue
        motion=budget.assess(path,clip_seconds,edit_seconds,size,crop_anchor=anchor)
        score=motion.get("candidate_fraction")
        attempt["motion_candidate_fraction"]=score
        if best is None or (score is not None and score>(best[2].get("candidate_fraction") or 0)):
            best=(0.,{**evidence,"crop_anchor":anchor},motion)
        if score is not None and score>=.60:
            break
    return best, attempts
