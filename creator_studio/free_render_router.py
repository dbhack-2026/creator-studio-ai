"""Zero-cost, provider-neutral reservations for verified LTX shot bundles.

No vendor calls, account creation, payments, or GPU allocation here. Adapters
must provide current evidence; a reservation is not a submitted render.
"""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import sqlite3
import time
import uuid

FRESH_SECONDS = 300
ACTIVE = ("reserved", "submitted", "unknown", "review")
HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class ProviderSnapshot:
    name: str
    observed_at: float
    available: bool
    production_permitted: bool
    zero_out_of_pocket_verified: bool
    compatible_profiles: tuple
    remaining_seconds: int
    setup_seconds: int
    render_seconds: int
    queue_seconds: int
    evidence: str
    # Adapter attests free quota in the provider's actual accounting units
    # (convert GPU multiples, per-call limits and startup costs before routing).
    required_quota_seconds: int

    def eligible(self, profile, now):
        numeric = (self.remaining_seconds, self.setup_seconds, self.render_seconds,
                   self.queue_seconds, self.required_quota_seconds)
        return (bool(self.name and self.evidence) and self.available is True
                and self.production_permitted is True
                and self.zero_out_of_pocket_verified is True
                and profile in self.compatible_profiles
                and 0 <= now-self.observed_at <= FRESH_SECONDS
                and all(type(n) is int and n >= 0 for n in numeric)
                and self.render_seconds > 0
                and self.required_quota_seconds >= self.setup_seconds+self.render_seconds
                and self.remaining_seconds >= self.required_quota_seconds)

    @property
    def eta(self):
        return self.queue_seconds+self.setup_seconds+self.render_seconds


class Router:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=10, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS attempts(
          id TEXT PRIMARY KEY, job TEXT NOT NULL, provider TEXT NOT NULL,
          state TEXT NOT NULL, evidence TEXT NOT NULL, updated REAL NOT NULL,
          provider_id TEXT, video_sha TEXT, tail_sha TEXT)""")
        self.db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_live_job
          ON attempts(job) WHERE state IN ('reserved','submitted','unknown','review','accepted')""")
        self.db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_live_provider
          ON attempts(provider) WHERE state IN ('reserved','submitted','unknown')""")

    def close(self):
        self.db.close()

    def reserve_bundle(self, bundle, snapshots, *, now=None):
        from .ltx25_story import load_bundle
        return self._reserve_verified(load_bundle(Path(bundle)), snapshots, now=now)

    def _reserve_verified(self, job, snapshots, *, now=None):
        # Only reserve_bundle is the public input boundary; it validates the
        # canonical job, graph and anchor bytes against the existing LTX profile.
        now = time.time() if now is None else now
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.db.execute("SELECT 1 FROM attempts WHERE job=? AND state!='closed_unrendered'",
                               (job["job_sha256"],)).fetchone():
                raise ValueError("Shot has an existing unresolved or accepted attempt")
            previous = job["predecessor"]
            if previous is not None:
                match = self.db.execute("""SELECT 1 FROM attempts WHERE job=? AND state='accepted'
                    AND video_sha=? AND tail_sha=?""", (previous["job_sha256"],
                    previous["video_sha256"], job["anchor_sha256"])).fetchone()
                if not match:
                    raise ValueError("Wait for accepted predecessor bytes and exact tail anchor")
            eligible = []
            for s in snapshots:
                if not s.eligible(job["profile"], now):
                    continue
                last = self.db.execute("SELECT MAX(updated) FROM attempts WHERE provider=?",
                                       (s.name,)).fetchone()[0]
                if last is not None and s.observed_at <= last:
                    continue  # refresh quota after any earlier reservation or debit
                if self.db.execute("""SELECT 1 FROM attempts WHERE provider=?
                    AND state IN ('reserved','submitted','unknown')""", (s.name,)).fetchone():
                    continue
                eligible.append(s)
            if not eligible:
                raise ValueError("No verified eligible zero-cost production provider")
            selected = min(eligible, key=lambda s:(s.eta,s.required_quota_seconds,s.name))
            attempt = uuid.uuid4().hex
            self.db.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)",
                (attempt,job["job_sha256"],selected.name,"reserved",selected.evidence,now,None,None,None))
            self.db.execute("COMMIT")
            return {"attempt_id":attempt,"job_sha256":job["job_sha256"],"provider":selected.name,
                    "state":"reserved","estimated_seconds":selected.eta,
                    "required_quota_seconds":selected.required_quota_seconds}
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def mark_submitted(self, attempt, provider_id):
        if not isinstance(provider_id,str) or not provider_id.strip():
            raise ValueError("Exact provider acknowledgement required")
        self._transition(attempt, ("reserved",), "submitted", provider_id=provider_id)

    def mark_unknown(self, attempt):
        self._transition(attempt, ("reserved","submitted"), "unknown")

    def close_unrendered(self, attempt, evidence):
        """Call only after independently verifying no render or active allocation."""
        if not isinstance(evidence,str) or not evidence.strip():
            raise ValueError("Verified terminal provider evidence required")
        self._transition(attempt, ("reserved","submitted","unknown"), "closed_unrendered",
                         evidence=evidence)

    def mark_review(self, attempt, provider_id, video_sha, evidence):
        """Adapter/operator verifies exact terminal provider job and output receipt."""
        if (not isinstance(provider_id,str) or not provider_id.strip()
                or not isinstance(video_sha,str) or not HEX.fullmatch(video_sha)
                or not isinstance(evidence,str) or not evidence.strip()):
            raise ValueError("Exact provider result identity and evidence required")
        result = self.db.execute("""UPDATE attempts SET state='review', updated=?,
             provider_id=?, video_sha=?, evidence=? WHERE id=?
             AND state IN ('submitted','unknown') AND (provider_id IS NULL OR provider_id=?)""",
             (time.time(),provider_id,video_sha,evidence,attempt,provider_id))
        if result.rowcount != 1:
            raise ValueError("Provider result does not match the live attempt")

    def accept_reviewed(self, attempt, bundle, output, expected_sha, *, visual_approved):
        """Explicit independent intake and visual approval; no auto-acceptance."""
        from .ltx25_story import load_bundle, _last_frame
        from .video_asset import _read
        job = load_bundle(Path(bundle))
        row = self.db.execute("SELECT job, state, video_sha FROM attempts WHERE id=?", (attempt,)).fetchone()
        if row != (job["job_sha256"], "review", expected_sha) or visual_approved is not True:
            raise ValueError("Exact reserved bundle and explicit visual approval required")
        if not isinstance(expected_sha,str) or not HEX.fullmatch(expected_sha):
            raise ValueError("Expected provider output SHA-256 required")
        data = _read(Path(output))
        if hashlib.sha256(data).hexdigest() != expected_sha:
            raise ValueError("Output SHA mismatch")
        # Same pinned decoder/geometry checks used when packaging the next shot.
        tail = hashlib.sha256(_last_frame(Path(output),expected_sha)).hexdigest()
        self._transition(attempt, ("review",), "accepted",
                         video_sha=expected_sha,tail_sha=tail)
        return {"video_sha256":expected_sha,"tail_sha256":tail}

    def _transition(self, attempt, allowed, state, **fields):
        columns = {"provider_id","evidence","video_sha","tail_sha"}
        if not set(fields) <= columns:
            raise ValueError("Unsupported receipt field")
        sets = ["state=?","updated=?"]+[f"{k}=?" for k in fields]
        args = [state,time.time(),*fields.values(),attempt,*allowed]
        placeholders = ",".join("?" for _ in allowed)
        result = self.db.execute(f"UPDATE attempts SET {','.join(sets)} WHERE id=? AND state IN ({placeholders})",args)
        if result.rowcount != 1:
            raise ValueError("Attempt missing or illegal state transition")
