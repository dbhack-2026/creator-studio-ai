"""Persisted local creative direction profile; never authorizes external media."""
import os
from .limits import cloud_mode

INTEGRATED = "integrated_v1"


def validate_profile(value):
    if value is None:
        return None
    if not isinstance(value, str) or value != INTEGRATED:
        raise ValueError("Unsupported direction profile")
    if cloud_mode():
        raise ValueError("Integrated direction is local-only")
    return value


def feature(profile, env):
    # Individual historical opt-ins remain available for legacy plans.
    return not cloud_mode() and (profile == INTEGRATED or os.getenv(env) == "1")
