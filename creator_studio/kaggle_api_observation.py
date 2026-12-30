"""Bounded CPU-only API observations for the existing private production gate.

Notebook versions are not an account-wide interactive session inventory.
Never infer stopped from a successful API call, quota, or terminal notebook.
"""
import math
import os
import re
import time
from decimal import Decimal
from . import kaggle_readiness_probe as probe

MAX_AGE_SECONDS = 300
QUOTA_MARGIN_SECONDS = 72  # two displayed 0.01 h units
MAX_RECENT_WORKERS = 5
CACHE_SLUG = "creator-ltx25-approved-cache"


def owned_refs(output):
    entries = probe.rows(output, {"ref"})
    refs = [row["ref"] for row in entries]
    if (not refs or len(refs) != len(set(refs))
            or any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*", ref) for ref in refs)
            or len({ref.split("/")[0] for ref in refs}) != 1):
        raise probe.Hold("HOLD_OWNED_METADATA_NOT_VERIFIED")
    return refs


def quota_snapshot(cli, owner, *, now=time.time):
    """Authenticate ownership and measure quota from official CLI; no session claim."""
    started = now()
    refs = owned_refs(cli.call("list", "--mine", "--csv", "--page", "1"))
    if any(ref.split("/")[0] != owner for ref in refs):
        raise probe.Hold("HOLD_WRONG_KAGGLE_ACCOUNT")
    remaining = probe.gpu_quota(cli._call("quota", "--format", "csv"))
    if remaining > Decimal(168):
        raise probe.Hold("HOLD_GPU_QUOTA_INVALID")
    if not 0 <= now() - started <= MAX_AGE_SECONDS:
        raise probe.Hold("HOLD_STALE_API_OBSERVATION")
    return {"owner": owner, "source": "kaggle_official_cli_quota",
            "free_seconds": max(0, int(remaining * 3600) - QUOTA_MARGIN_SECONDS),
            "observed_at": started, "session_state": "unknown"}


def combine(snapshot, sessions=None, *, owner, now=None):
    """Only fresh independent trusted session evidence can mark a launch idle."""
    now = time.time() if now is None else now
    def fresh(value):
        return type(value) in (float, int) and math.isfinite(value) and 0 <= now-value <= MAX_AGE_SECONDS
    if (not isinstance(snapshot, dict)
            or set(snapshot) != {"owner", "source", "free_seconds", "observed_at", "session_state"}
            or snapshot["owner"] != owner or snapshot["source"] != "kaggle_official_cli_quota"
            or snapshot["session_state"] != "unknown"
            or type(snapshot["free_seconds"]) is not int
            or not 0 <= snapshot["free_seconds"] <= 168*3600
            or not fresh(snapshot["observed_at"])):
        return None
    result = {key: snapshot[key] for key in ("free_seconds", "observed_at", "session_state")}
    if sessions is None:
        return result
    if (not isinstance(sessions, dict)
            or set(sessions) != {"owner", "source", "observed_at", "session_state"}
            or sessions["owner"] != owner or sessions["source"] != "kaggle_authenticated_all_sessions_panel"
            or sessions["session_state"] not in ("stopped", "running", "unknown")
            or not fresh(sessions["observed_at"])):
        return result
    return {**result, "observed_at": min(result["observed_at"], sessions["observed_at"]),
            "session_state": sessions["session_state"]}


def verify_cache(output, sizes):
    """Confirm the five exact file sizes under one common mounted prefix."""
    entries = probe.rows(output, {"name", "size"})
    prefixes = set()
    for name, expected_size in sizes.items():
        matches = [row for row in entries if row["name"] == name or row["name"].endswith("/"+name)]
        if len(matches) != 1 or matches[0]["size"] != str(expected_size):
            raise probe.Hold("HOLD_APPROVED_CACHE_INVENTORY")
        prefix = matches[0]["name"][:-len(name)]
        if prefix and not re.fullmatch(r"(?:[a-zA-Z0-9_-]+/)+", prefix):
            raise probe.Hold("HOLD_APPROVED_CACHE_INVENTORY")
        prefixes.add(prefix)
    if len(prefixes) != 1:
        raise probe.Hold("HOLD_APPROVED_CACHE_INVENTORY")


def preflight(cli, sizes, *, required_seconds, emit=print):
    """Private metadata only; report fixed diagnostics, never account/quota details."""
    refs = owned_refs(cli.call("list", "--mine", "--csv", "--page", "1", "--sort-by", "dateRun"))
    owner = refs[0].split("/")[0]
    snapshot = quota_snapshot(cli, owner)
    emit("KAGGLE_CONSERVATIVE_GPU_QUOTA_OK")
    emit("KAGGLE_QUOTA_SUPPORTS_ONE_COLD_SHOT" if snapshot["free_seconds"] >= required_seconds
         else "HOLD_INSUFFICIENT_QUOTA_FOR_COLD_SHOT")
    datasets = owned_refs(cli._call("datasets", "list", "--mine", "--csv", "--page", "1"))
    target = owner + "/" + CACHE_SLUG
    if datasets.count(target) != 1:
        raise probe.Hold("HOLD_APPROVED_CACHE_NOT_VISIBLE")
    verify_cache(cli._call("datasets", "files", target, "--csv", "--page-size", "200"), sizes)
    emit("KAGGLE_APPROVED_CACHE_SIZE_INVENTORY_OK")
    recent = [ref for ref in refs if re.fullmatch(r"[a-z0-9_-]+/creator-shot-[0-9a-f]{32}", ref)][:MAX_RECENT_WORKERS]
    states = []
    for ref in recent:
        try:
            states.append(cli.status(ref+"/1"))
        except Exception:
            states.append("unknown")
    if not states or any(s == "unknown" for s in states):
        emit("HOLD_RECENT_BATCH_STATUS_INCOMPLETE")
    elif any(s in ("queued", "running") for s in states):
        emit("HOLD_RECENT_BATCH_ACTIVE")
    else:
        emit("KAGGLE_RECENT_BATCH_STATUSES_TERMINAL")
    emit("ACCOUNT_WIDE_SESSION_STATE_UNVERIFIED")
    emit("GPU_DISPATCH_DISABLED")


def main():
    if not os.environ.get("KAGGLE_API_TOKEN", "").strip():
        print("HOLD_SECRET_NOT_CONFIGURED")
        return 1
    try:
        from .kaggle_ltx25_adapter import CLI
        from . import ltx25_production as production
        preflight(CLI(), production.restore.WEIGHT_SIZES, required_seconds=(
            production.restore.MIN_RESTORE_SECONDS + production.budget.MIN_RENDER_SECONDS
            + production.restore.worker.RESERVE_SECONDS))
    except probe.Hold as exc:
        print(str(exc))
        return 1
    except Exception:
        print("HOLD_API_PRODUCTION_PREFLIGHT_FAILED")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
