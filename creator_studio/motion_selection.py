"""Bounded pre-edit clip comparison. Ranking is a residual-motion proxy only."""
import time
from .frame_motion import sample_shot


class MotionSelectionBudget:
    def __init__(self, enabled):
        self.enabled=enabled
        self.remaining_seconds=24.0
        self.remaining_probes=16
        self.remaining_extra_downloads=4

    def available(self):
        return self.enabled and self.remaining_seconds>0 and self.remaining_probes>0

    def reserve_alternative(self):
        if not self.available() or self.remaining_extra_downloads<=0:
            return False
        self.remaining_extra_downloads-=1
        return True

    def assess(self, path, clip_seconds, edit_seconds, size):
        if not self.available():
            return {"status":"not_sampled_budget_or_policy","candidate_fraction":None}
        self.remaining_probes-=1
        start=time.monotonic()
        try:
            evidence=sample_shot(path,0,min(clip_seconds,edit_seconds),
                                 deadline=start+min(5.,self.remaining_seconds),output_size=size)
        finally:
            self.remaining_seconds=max(0.,self.remaining_seconds-(time.monotonic()-start))
        # Do not credit unobserved loop repetitions or unmeasured time.
        fraction=(round(min(1.,evidence["candidate_seconds"]/edit_seconds),4)
                  if evidence["status"]=="sampled" else None)
        return {"status":evidence["status"],"candidate_fraction":fraction,
                "sample_count":evidence.get("sample_count",0),
                "method":"source_interval_output_crop_localized_residual",
                "purposeful_motion_verified":False}
