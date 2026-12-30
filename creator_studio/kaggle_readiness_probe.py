"""Read-only Kaggle connectivity gate. No downloads, notebook pushes or GPU starts."""
import csv
import io
import os
import re
import subprocess
from decimal import Decimal

COMMANDS = {
    "DATASETS": ("datasets", "list", "--mine", "--csv", "--page", "1"),
    "QUOTA": ("quota", "--format", "csv"),
    "NOTEBOOKS": ("kernels", "list", "--mine", "--csv", "--page", "1"),
}

class Hold(Exception):
    """A fixed, non-sensitive diagnostic code."""

def call(kind):
    try:
        result = subprocess.run(
            ["kaggle", *COMMANDS[kind]], capture_output=True, text=True,
            timeout=45, check=False,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise Hold(f"HOLD_{kind}_CLI_UNAVAILABLE") from None
    if result.returncode or len(result.stdout) > 65536:
        raise Hold(f"HOLD_{kind}_API_FAILED")
    return result.stdout

def rows(output, required):
    reader = csv.DictReader(io.StringIO(output), strict=True)
    if (not reader.fieldnames or not required <= set(reader.fieldnames)
            or len(reader.fieldnames) != len(set(reader.fieldnames))):
        raise Hold("HOLD_UNRECOGNIZED_METADATA")
    parsed = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in parsed):
        raise Hold("HOLD_UNRECOGNIZED_METADATA")
    return parsed

def owned_metadata(output):
    parsed = rows(output, {"ref"})
    if not parsed or any(not re.fullmatch(r"[\w.-]+/[\w.-]+", row["ref"]) for row in parsed):
        raise Hold("HOLD_OWNED_METADATA_NOT_VERIFIED")

def hours(value):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,6})?h?", value):
        raise Hold("HOLD_GPU_QUOTA_INVALID")
    return Decimal(value.removesuffix("h"))

def gpu_quota(output):
    parsed = rows(output, {"resource", "used", "remaining", "total", "refreshAt"})
    gpu = [row for row in parsed if row["resource"] == "GPU"]
    if len(gpu) != 1:
        raise Hold("HOLD_GPU_QUOTA_NOT_VERIFIED")
    used, remaining, total = (hours(gpu[0][key]) for key in ("used", "remaining", "total"))
    if remaining > total or abs(remaining - max(Decimal(0), total - used)) > Decimal("0.02"):
        raise Hold("HOLD_GPU_QUOTA_INVALID")
    return remaining

def main():
    if not os.environ.get("KAGGLE_API_TOKEN", "").strip():
        print("HOLD_SECRET_NOT_CONFIGURED")
        return 1
    try:
        owned_metadata(call("DATASETS"))
        print("KAGGLE_OWNED_DATASET_METADATA_OK")
        remaining = gpu_quota(call("QUOTA"))
        print("KAGGLE_GPU_QUOTA_READ_OK")
        print("KAGGLE_GPU_QUOTA_ZERO" if remaining == 0 else "KAGGLE_GPU_QUOTA_NONZERO")
        owned_metadata(call("NOTEBOOKS"))
        print("KAGGLE_OWNED_NOTEBOOK_METADATA_OK")
    except Hold as exc:
        print(str(exc))
        return 1
    except Exception:
        # No tracebacks, response bodies, account names or credentials in public CI.
        print("HOLD_UNRECOGNIZED_PROVIDER_METADATA")
        return 1
    print("KAGGLE_READ_ONLY_API_OK")
    print("ACCOUNT_WIDE_SESSION_STATE_UNVERIFIED")
    print("GPU_DISPATCH_DISABLED")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
