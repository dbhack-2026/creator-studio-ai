"""Read-only discovery of saved controller state and exact worker outcomes.

This is not account-wide session enumeration. Never download or restore a
latest-version ledger from an unbound metadata result; require private,
version-bound state and independent integrity verification first.
"""
import os
import re
from . import kaggle_readiness_probe as probe
from . import kaggle_api_observation as api
from .kaggle_ltx25_adapter import CLI, ProviderError

CONTROLLER_SLUG = "creator-studio-cpu-controller"
LEDGER_NAME = "creator-pilot-ledger/jobs.sqlite3"
TERMINAL = {"succeeded", "failed", "cancelled"}
ACTIVE = {"queued", "running"}
ERRORS = {"NOT_FOUND", "AUTHENTICATION", "ACCESS_DENIED", "TIMEOUT", "RATE_LIMIT",
          "CONFLICT", "BAD_REQUEST", "OUTPUT_LIMIT", "PROVIDER_ERROR"}


def notebook_status(cli, ref):
    try:
        value = cli.status(ref)
    except ProviderError as exc:
        return "unknown", exc.category if exc.category in ERRORS else "PROVIDER_ERROR"
    except Exception:
        return "unknown", "PROVIDER_ERROR"
    if value in TERMINAL | ACTIVE:
        return value, "VERIFIED"
    return "unknown", "UNRECOGNIZED_STATUS"


def recent_worker_diagnostics(cli, refs, *, emit=print):
    workers = [ref for ref in refs if re.fullmatch(r"[a-z0-9_-]+/creator-shot-[0-9a-f]{32}", ref)]
    states = [notebook_status(cli, ref + "/1") for ref in workers[:api.MAX_RECENT_WORKERS]]
    if not states:
        emit("HOLD_NO_MATCHING_RECENT_CREATOR_WORKERS")
    # An observed active batch must not be masked by an ambiguous sibling.
    if any(state in ACTIVE for state, _ in states):
        emit("HOLD_RECENT_BATCH_ACTIVE")
    if not states or any(state == "unknown" for state, _ in states):
        emit("HOLD_RECENT_BATCH_STATUS_INCOMPLETE")
    elif all(state in TERMINAL for state, _ in states):
        emit("KAGGLE_RECENT_BATCH_STATUSES_TERMINAL")
    for category in sorted({cause for state, cause in states if state == "unknown"}):
        emit("HOLD_BATCH_STATUS_" + category)
    if any(state in TERMINAL for state, _ in states):
        emit("KAGGLE_AT_LEAST_ONE_EXACT_BATCH_TERMINAL")


def controller_inventory(cli, owner, *, emit=print):
    ref = owner + "/" + CONTROLLER_SLUG
    # Unversioned latest-only discovery. Neither its status nor file listing
    # proves there is no newer session or provides a recoverable checkpoint.
    state, category = notebook_status(cli, ref)
    if state != "succeeded":
        emit("HOLD_CONTROLLER_LATEST_NOT_SUCCESSFUL")
        if state == "unknown":
            emit("HOLD_CONTROLLER_STATUS_" + category)
        elif state in ACTIVE:
            emit("HOLD_CONTROLLER_SAVED_RUN_ACTIVE")
        return
    emit("KAGGLE_CONTROLLER_LATEST_SAVED_RUN_COMPLETE")
    try:
        output = cli.call("files", ref, "--csv", "--page-size", "200")
        entries = probe.rows(output, {"name", "size"})
    except Exception:
        emit("HOLD_CONTROLLER_OUTPUT_INVENTORY_UNVERIFIED")
        return
    names = [row["name"] for row in entries]
    ledger_rows = [row for row in entries if row["name"] == LEDGER_NAME]
    if len(names) != len(set(names)):
        emit("HOLD_CONTROLLER_OUTPUT_INVENTORY_UNVERIFIED")
        return
    if (len(ledger_rows) == 1 and re.fullmatch(r"[0-9]{1,12}", ledger_rows[0]["size"])
            and 0 < int(ledger_rows[0]["size"]) <= 16*1024*1024):
        emit("KAGGLE_CONTROLLER_SAVED_LEDGER_METADATA_VISIBLE")
    else:
        emit("HOLD_CONTROLLER_SAVED_LEDGER_NOT_VERIFIED")
    emit("HOLD_CONTROLLER_EXACT_VERSION_AND_PRIVATE_STATE_REQUIRED")


def inspect(cli, *, emit=print):
    refs = api.owned_refs(cli.call("list", "--mine", "--csv", "--page", "1", "--sort-by", "dateRun"))
    owner = refs[0].split("/")[0]
    recent_worker_diagnostics(cli, refs, emit=emit)
    controller_inventory(cli, owner, emit=emit)
    emit("ACCOUNT_WIDE_SESSION_STATE_UNVERIFIED")
    emit("GPU_DISPATCH_DISABLED")


def main():
    if not os.environ.get("KAGGLE_API_TOKEN", "").strip():
        print("HOLD_SECRET_NOT_CONFIGURED")
        return 1
    try:
        inspect(CLI())
    except probe.Hold as exc:
        print(str(exc))
        return 1
    except Exception:
        print("HOLD_CONTROLLER_DISCOVERY_FAILED")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
