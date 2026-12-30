"""Private durable external-shot ledger. No network, GPU start or publication.

Use one ledger per GPU account; submit a provider request only once after a
newly committed intent, and reconcile every ambiguous outcome. The caller
still needs actual provider authorization, quota/preflight and receipts.
"""
import argparse
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
import time
import uuid

from . import (generative_shot as worker, ltx25_production as production,
               ltx25_supervisor as supervisor, ltx25_intake as intake, visual_asset)
from .scene_contract import _text

MAX_PROJECTS = 8
MAX_ATTEMPTS = 2
MAX_STORY_BYTES = 128 * 1024
ACTIVE = ("intent", "unknown", "queued", "running", "succeeded", "failed", "rejected")
TRANSITIONS = {
    "intent": {"unknown", "queued", "running", "succeeded", "failed"},
    "unknown": {"unknown", "queued", "running", "succeeded", "failed"},
    "queued": {"queued", "running", "unknown", "succeeded", "failed"},
    "running": {"running", "unknown", "succeeded", "failed"},
    "succeeded": {"succeeded"}, "failed": {"failed"},
}
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, story TEXT NOT NULL, created REAL NOT NULL)",
    """CREATE TABLE IF NOT EXISTS attempts(
       id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
       chapter INTEGER NOT NULL, scene TEXT NOT NULL, job_sha TEXT NOT NULL,
       bundle TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
       ('intent','unknown','queued','running','succeeded','failed','rejected','accepted','closed')),
       provider_id TEXT UNIQUE, evidence TEXT NOT NULL, receipt TEXT, review TEXT,
       source_sha TEXT, quota TEXT NOT NULL, updated REAL NOT NULL,
       retry INTEGER NOT NULL DEFAULT 0 CHECK(retry IN (0,1)), UNIQUE(job_sha,retry))""",
    """CREATE UNIQUE INDEX IF NOT EXISTS single_unresolved_attempt ON attempts((1))
       WHERE state IN ('intent','unknown','queued','running','succeeded','failed','rejected')""",
    """CREATE UNIQUE INDEX IF NOT EXISTS single_accepted_scene ON attempts(project_id,scene)
       WHERE state='accepted'""",
    """CREATE UNIQUE INDEX IF NOT EXISTS unique_accepted_source ON attempts(project_id,source_sha)
       WHERE state='accepted'""",
    "CREATE TABLE IF NOT EXISTS config(key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS events(
       id INTEGER PRIMARY KEY, attempt_id TEXT NOT NULL REFERENCES attempts(id),
       state TEXT NOT NULL, provider_id TEXT, evidence TEXT NOT NULL, at REAL NOT NULL)""",

)


def _json(value):
    return worker._canonical(value).decode("utf-8")


def _private_root(path, *, existing_only=False):
    worker._local()
    if not path:
        raise ValueError("Set CREATOR_LTX25_LEDGER_ROOT to a private local directory")
    p = Path(path).absolute()
    if p.resolve() != p:
        raise ValueError("Ledger directory must not traverse symlinks")
    if not existing_only:
        p.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = p.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Ledger directory must be owner-only (0700)")
    return p


class Ledger:
    """A single account's bounded SQLite metadata; media remains in existing stores."""

    def __init__(self, root=None, *, existing_only=False):
        self.root = _private_root(root or os.getenv("CREATOR_LTX25_LEDGER_ROOT"), existing_only=existing_only)
        self.path = self.root / "jobs.sqlite3"
        if not os.getenv("CREATOR_VIDEO_ROOT"):
            raise ValueError("Set the existing private CREATOR_VIDEO_ROOT")
        self.video_root = str(Path(os.environ["CREATOR_VIDEO_ROOT"]).resolve())
        # SQLite creates files using process umask; explicitly create owner-only.
        if not existing_only:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        info = self.path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
                info.st_mode & 0o077 or info.st_nlink != 1):
            raise ValueError("Unsafe ledger database")
        with self._transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in ((1, 2) if existing_only else (0, 1, 2)):
                raise ValueError("Unsupported ledger schema")
            if existing_only:
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if (not {"projects","attempts","config","events"} <= tables
                        or [row[0] for row in db.execute("PRAGMA quick_check")] != ["ok"]
                        or db.execute("SELECT value FROM config WHERE key='video_root'").fetchone() is None):
                    raise ValueError("Existing ledger integrity or schema failed; recover private state")
            if version == 1:
                # Rebuild both sides of the FK inside the same locked transaction.
                db.execute("ALTER TABLE attempts RENAME TO attempts_v1")
                db.execute("ALTER TABLE events RENAME TO events_v1")
                db.execute(SCHEMA[1])
                db.execute(SCHEMA[-1])
                db.execute("INSERT INTO attempts SELECT *,0 FROM attempts_v1")
                db.execute("INSERT INTO events SELECT * FROM events_v1")
                db.execute("DROP TABLE events_v1")
                db.execute("DROP TABLE attempts_v1")
            for sql in SCHEMA:
                db.execute(sql)
            db.execute("INSERT OR IGNORE INTO config VALUES('video_root',?)",(self.video_root,))
            if db.execute("SELECT value FROM config WHERE key='video_root'").fetchone()[0] != self.video_root:
                raise ValueError("Existing ledger requires the same video asset store")
            db.execute("PRAGMA user_version=2")

    @contextmanager
    def _transaction(self):
        worker._local()
        if str(Path(os.environ.get("CREATOR_VIDEO_ROOT","")).resolve()) != self.video_root:
            raise ValueError("Video asset store changed")
        # Never silently recreate a missing database during a later tick.
        db = sqlite3.connect(self.path.as_uri()+"?mode=rw", uri=True, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA max_page_count=4096")  # metadata <= ~16 MiB at default page size
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _path(self, relative):
        if not isinstance(relative,str) or not relative or len(relative)>512:
            raise ValueError("Expected a bounded relative artifact path")
        p = Path(relative)
        if p.is_absolute() or ".." in p.parts or p.as_posix()!=relative or p==Path("."):
            raise ValueError("Expected a canonical path inside private ledger root")
        full = self.root / p
        if full.resolve() != full or not full.is_relative_to(self.root) or not full.exists():
            raise ValueError("Artifact missing or unsafe; restore verified private files")
        return full

    @staticmethod
    def _project(db, project_id):
        row = db.execute("SELECT * FROM projects WHERE id=?",(project_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown project")
        story = json.loads(row["story"])
        if worker._digest(worker._canonical(story)) != project_id:
            raise ValueError("Persisted story identity changed")
        return story

    @staticmethod
    def _active(db):
        return db.execute("SELECT * FROM attempts WHERE state IN (?,?,?,?,?,?,?)",ACTIVE).fetchone()

    @staticmethod
    def _attempt(db, attempt_id):
        row = db.execute("SELECT * FROM attempts WHERE id=?",(attempt_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown attempt")
        return row

    @staticmethod
    def _view(row):
        return {k:row[k] for k in ("id","project_id","chapter","scene","job_sha","bundle",
                                  "state","provider_id","evidence","receipt","source_sha","updated")}

    @staticmethod
    def _event(db, row):
        # Only meaningful state transitions are recorded; routine polling cannot
        # inflate the ledger. Reserve room for terminal/review records.
        if db.execute("SELECT COUNT(*) FROM events WHERE attempt_id=?",(row["id"],)).fetchone()[0]>=64:
            raise ValueError("Attempt history budget exhausted; reconcile manually")
        db.execute("INSERT INTO events(attempt_id,state,provider_id,evidence,at) VALUES(?,?,?,?,?)",
                   (row["id"],row["state"],row["provider_id"],row["evidence"],row["updated"]))

    def _prefixes(self, db, project_id, story):
        result = [[] for _ in story["chapters"]]
        rows = db.execute("""SELECT * FROM attempts WHERE project_id=? AND state='accepted'
                             ORDER BY chapter, rowid""",(project_id,))
        for row in rows:
            result[row["chapter"]].append((self._path(row["bundle"]),self._path(row["receipt"]),
                                             json.loads(row["review"])))
        return result

    def create(self, story):
        # Existing validated story contract remains the single source of truth.
        production.plan_story(story,free_seconds=0)
        data = _json(story)
        if len(data.encode()) > MAX_STORY_BYTES:
            raise ValueError("Story manifest outside metadata budget")
        project_id = worker._digest(data.encode())
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM projects WHERE id=?",(project_id,)).fetchone():
                self._project(db,project_id)
                return {"project_id":project_id,"created":False}
            if db.execute("SELECT COUNT(*) FROM projects").fetchone()[0]>=MAX_PROJECTS:
                raise ValueError("Project budget exhausted; no automatic deletion")
            db.execute("INSERT INTO projects VALUES(?,?,?)",(project_id,data,time.time()))
        return {"project_id":project_id,"created":True}

    def _decision(self, db, project_id, story, prefixes, quota, keyframe_ready):
        active = self._active(db)
        if active is not None:
            if active["project_id"] != project_id:
                return {"action":"HOLD_OTHER_PROJECT","blocking_attempt_id":active["id"],
                        "gpu_started":False,"published":False}
            if active["provider_id"] is None:
                return {"action":"RECONCILE_EXISTING_ATTEMPT","attempt_id":active["id"],
                        "scene_id":active["scene"],"provider_job_id":None,
                        "gpu_started":False,"published":False}
            state = {"intent":"unknown","rejected":"failed"}.get(active["state"],active["state"])
            task = {"scene_id":active["scene"],"state":state,"provider_job_id":active["provider_id"]}
        else:
            task = None
        return supervisor.decide(story,prefixes,quota=quota,now=time.time(),
                                 task=task,keyframe_ready=keyframe_ready)

    def status(self, project_id, *, quota=None, keyframe_ready=False):
        with self._transaction() as db:
            story = self._project(db,project_id)
            prefixes = self._prefixes(db,project_id,story)
            decision = self._decision(db,project_id,story,prefixes,quota,keyframe_ready)
            rows = db.execute("SELECT * FROM attempts WHERE project_id=? ORDER BY rowid",(project_id,))
            rows = list(rows)
            events = db.execute("""SELECT e.attempt_id,e.state,e.provider_id,e.evidence,e.at
                                  FROM events e JOIN attempts a ON e.attempt_id=a.id
                                  WHERE a.project_id=? ORDER BY e.id""",(project_id,))
            return {"project_id":project_id,"decision":decision,
                    "attempts":[self._view(r) for r in rows],"events":[dict(r) for r in events],
                    "reviewed_shots":sum(map(len,prefixes)),
                    "network_calls":False,"published":False}

    def reserve(self, project_id, bundle, *, quota, opening_keyframe_approved=False, retry_cancelled=None, max_project_seconds=None, authorization_expires_at=None):
        """Commit a single intent before returning a one-time submission ticket.

        Ordinary repeat calls never return a new ticket. A crash before or after a
        provider request leaves an unresolved intent and requires reconciliation.
        The ticket is not permission to bypass free-quota/worker preflight.
        """
        with self._transaction() as db:
            story = self._project(db,project_id)
            active = self._active(db)
            if active is not None:
                if active["project_id"] != project_id:
                    return {"new_intent":False,"action":"HOLD_OTHER_PROJECT",
                            "blocking_attempt_id":active["id"],"gpu_started":False}
                return {"new_intent":False,"action":"RECONCILE_EXISTING_ATTEMPT",
                        "attempt":self._view(active),"gpu_started":False}
            prefixes = self._prefixes(db,project_id,story)
            decision = self._decision(db,project_id,story,prefixes,quota,opening_keyframe_approved)
            if decision["action"] != "PREPARE_NEXT_SHOT_ONLY":
                return {"new_intent":False,"decision":decision}
            i, scene = decision["chapter_index"],decision["scene_id"]
            if db.execute("SELECT COUNT(*) FROM attempts WHERE project_id=? AND scene=?",
                          (project_id,scene)).fetchone()[0]>=MAX_ATTEMPTS:
                return {"new_intent":False,"action":"HOLD_ATTEMPT_BUDGET"}
            d = production.plan_story(story,free_seconds=0)["chapters"][i]["direction"]
            path = self._path(bundle)
            job = intake._job_for(d,path)
            # Do not trust a caller-created bundle merely because its scene ID
            # matches. Its anchor must be the exact validated preceding tail.
            _, _, prior = production._verified_prefix(d,prefixes[i])
            if job["scene_id"] != scene:
                raise ValueError("Bundle is not the next approved story shot")
            if prior is None:
                if job["predecessor"] is not None:
                    raise ValueError("Opening shot must not have a predecessor")
            else:
                _, prev, ref, tail = prior
                expected = {"job_sha256":prev["job_sha256"],"video_sha256":ref["sha256"],
                            "frame_index":48,"review":"operator_attested_not_independently_verified"}
                if job["predecessor"]!=expected or visual_asset._read(path/(job["anchor_sha256"]+".png"))!=tail:
                    raise ValueError("Bundle anchor is not the approved prior tail")
            prior = db.execute("SELECT * FROM attempts WHERE job_sha=?", (job["job_sha256"],)).fetchall()
            retry = retry_cancelled is not None
            if retry:
                old = prior[0] if len(prior)==1 else None
                if (not old or old["id"]!=retry_cancelled or old["state"]!="closed"
                        or old["project_id"]!=project_id or old["scene"]!=scene or old["bundle"]!=bundle
                        or not (old["provider_id"] or "").endswith("/creator-shot-"+old["id"]+"/1")):
                    return {"new_intent":False,"action":"HOLD_INVALID_CANCELLED_RETRY"}
                history = db.execute("SELECT state,evidence FROM events WHERE attempt_id=? ORDER BY id",
                                     (old["id"],)).fetchall()
                # Ignore only inconclusive poll observations. A witnessed running
                # state, another submission, or any other event still blocks retry.
                definitive = [e for e in history if not (
                    e["state"]=="unknown" and e["evidence"]=="Kaggle CLI status: unknown")]
                if ([e["state"] for e in definitive]!=["intent","unknown","queued","failed","closed"]
                        or definitive[-2]["evidence"]!="Kaggle CLI status: cancelled"):
                    return {"new_intent":False,"action":"HOLD_INVALID_CANCELLED_RETRY"}
            elif prior:
                return {"new_intent":False,"action":"HOLD_ALREADY_RECORDED_JOB"}
            # Review verification may be slow. Recheck elapsed time just before committing.
            age = time.time()-quota["observed_at"]
            if not 0<=age<=supervisor.MAX_QUOTA_AGE_SECONDS:
                return {"new_intent":False,"action":"OBSERVE_PROVIDER_QUOTA"}
            if quota["free_seconds"]-math.ceil(age)<decision["required_seconds"]:
                return {"new_intent":False,"action":"HOLD_INSUFFICIENT_FREE_QUOTA"}
            if max_project_seconds is not None:
                if type(max_project_seconds) is not int or not 0 < max_project_seconds <= 7*86400:
                    raise ValueError("Invalid project GPU budget")
                # Charge the full reserved ceiling even for unresolved or failed jobs.
                # This is deliberately conservative and includes legacy attempts.
                used = sum(min(supervisor.worker.MAX_SESSION_SECONDS, json.loads(row[0])["free_seconds"])
                           for row in db.execute("SELECT quota FROM attempts WHERE project_id=?", (project_id,)))
                charge = min(supervisor.worker.MAX_SESSION_SECONDS, quota["free_seconds"])
                if used + charge > max_project_seconds:
                    return {"new_intent":False,"action":"HOLD_PROJECT_GPU_BUDGET",
                            "reserved_seconds":used,"budget_seconds":max_project_seconds}
            if authorization_expires_at is not None:
                if (type(authorization_expires_at) not in (int, float)
                        or not math.isfinite(authorization_expires_at)
                        or time.time() >= authorization_expires_at):
                    return {"new_intent":False,"action":"HOLD_EXPIRED_PROJECT_AUTHORIZATION"}
            attempt_id = uuid.uuid4().hex
            db.execute("""INSERT INTO attempts(id,project_id,chapter,scene,job_sha,bundle,state,evidence,quota,updated,retry)
                          VALUES(?,?,?,?,?,?,'intent',?,?,?,?)""",
                       (attempt_id,project_id,i,scene,job["job_sha256"],bundle,
                        "Submission intent recorded; no provider call made",_json(quota),time.time(),int(retry)))
            self._event(db,self._attempt(db,attempt_id))
            result = {"new_intent":True,"action":"INTENT_COMMITTED",
                      "attempt":self._view(self._attempt(db,attempt_id)),"gpu_started":False}
        return result

    def observe(self, attempt_id, *, state, provider_id, evidence):
        """Record a caller-observed provider state; never infer a terminal outcome."""
        evidence = _text(evidence,"provider evidence",500)
        if provider_id is not None and (not isinstance(provider_id,str) or
                not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,200}",provider_id)):
            raise ValueError("Invalid provider job identifier")
        with self._transaction() as db:
            row = self._attempt(db,attempt_id)
            if state not in TRANSITIONS.get(row["state"],set()):
                raise ValueError("Invalid provider transition")
            if row["provider_id"] is not None and provider_id != row["provider_id"]:
                raise ValueError("Provider job identity cannot change")
            if provider_id is None and state!="unknown":
                raise ValueError("Observed job state requires its provider ID")
            if provider_id is not None and db.execute("SELECT 1 FROM attempts WHERE provider_id=? AND id<>?",
                                                      (provider_id,attempt_id)).fetchone():
                raise ValueError("Provider job already bound")
            if state==row["state"] and provider_id==row["provider_id"]:
                return self._view(row)
            # Reserve the final event slots for terminal and review transitions.
            count = db.execute("SELECT COUNT(*) FROM events WHERE attempt_id=?",(attempt_id,)).fetchone()[0]
            if count>=60 and state not in ("succeeded","failed"):
                raise ValueError("Observation history budget exceeded; reconcile terminal state")
            db.execute("UPDATE attempts SET state=?,provider_id=?,evidence=?,updated=? WHERE id=?",
                       (state,provider_id,evidence,time.time(),attempt_id))
            updated = self._attempt(db,attempt_id)
            self._event(db,updated)
            return self._view(updated)

    def review(self, attempt_id, receipt, *, visual_pass, action_pass, evidence):
        """Accept or reject actual staged clip bytes under the existing review gate."""
        with self._transaction() as db:
            row = self._attempt(db,attempt_id)
            if row["state"] != "succeeded":
                raise ValueError("Only a reconciled successful provider job may be reviewed")
            story = self._project(db,row["project_id"])
            prefixes = self._prefixes(db,row["project_id"],story)
            decision = self._decision(db,row["project_id"],story,prefixes,None,False)
            if decision["action"]!="RETRIEVE_AND_REVIEW_SHOT" or decision["scene_id"]!=row["scene"]:
                raise ValueError("Not the next pending shot")
            d = production.plan_story(story,free_seconds=0)["chapters"][row["chapter"]]["direction"]
            bundle,path = self._path(row["bundle"]),self._path(receipt)
            review = production.attest(d,bundle,path,visual_pass=visual_pass,action_pass=action_pass,evidence=evidence)
            if review["job_sha256"] != row["job_sha"]:
                raise ValueError("Returned review is for a different reserved bundle")
            state = "accepted" if visual_pass and action_pass else "rejected"
            if state == "accepted":
                production._verified_prefix(d,[*prefixes[row["chapter"]],(bundle,path,review)])
                if db.execute("SELECT 1 FROM attempts WHERE project_id=? AND state='accepted' AND source_sha=?",
                              (row["project_id"],review["source_sha256"])).fetchone():
                    raise ValueError("Cannot reuse identical source across story shots")
            db.execute("""UPDATE attempts SET state=?,receipt=?,review=?,source_sha=?,evidence=?,updated=? WHERE id=?""",
                       (state,receipt,_json(review),review["source_sha256"],review["operator_evidence"],time.time(),attempt_id))
            updated = self._attempt(db,attempt_id)
            self._event(db,updated)
            return self._view(updated)

    def resolve(self, attempt_id, *, evidence, provider_stopped, no_submission_confirmed=False):
        """Explicit operator reconciliation only; does not dispatch a retry."""
        evidence = _text(evidence,"resolution evidence",500)
        if provider_stopped is not True:
            raise ValueError("Confirm provider stopped before closing a failed attempt")
        with self._transaction() as db:
            row = self._attempt(db,attempt_id)
            if row["state"] not in ("failed","rejected"):
                if not (row["state"] in ("intent","unknown") and row["provider_id"] is None
                        and no_submission_confirmed is True):
                    raise ValueError("Hold: unresolved provider submission or job")
            db.execute("UPDATE attempts SET state='closed',evidence=?,updated=? WHERE id=?",
                       (evidence,time.time(),attempt_id))
            updated = self._attempt(db,attempt_id)
            self._event(db,updated)
            return self._view(updated)

    def assembly_inputs(self, project_id):
        with self._transaction() as db:
            story = self._project(db,project_id)
            prefixes = self._prefixes(db,project_id,story)
            decision = supervisor.decide(story,prefixes)
            if decision["action"]!="ASSEMBLE_AND_REVIEW_PRIVATE_FILM" or self._active(db) is not None:
                raise ValueError("Complete and reconcile all reviewed shots before assembly")
            return {"story":story,"reviewed_prefixes":[[(str(a),str(b),r) for a,b,r in p] for p in prefixes],
                    "published":False}


def _read_json(filename, limit=MAX_STORY_BYTES):
    path = Path(filename)
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:
        raise ValueError("Expected bounded local JSON")
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    create=sub.add_parser("create");create.add_argument("story")
    status=sub.add_parser("status");status.add_argument("project_id")
    status.add_argument("--quota");status.add_argument("--opening-approved",action="store_true")
    reserve=sub.add_parser("reserve");reserve.add_argument("project_id");reserve.add_argument("bundle")
    reserve.add_argument("--quota",required=True);reserve.add_argument("--opening-approved",action="store_true")
    observe=sub.add_parser("observe");observe.add_argument("attempt_id")
    observe.add_argument("--state",required=True,choices=("unknown","queued","running","succeeded","failed"))
    observe.add_argument("--provider-id");observe.add_argument("--evidence",required=True)
    review=sub.add_parser("review");review.add_argument("attempt_id");review.add_argument("receipt")
    review.add_argument("--visual",required=True,choices=("pass","fail"))
    review.add_argument("--action",required=True,choices=("pass","fail"))
    review.add_argument("--evidence",required=True)
    resolve=sub.add_parser("resolve");resolve.add_argument("attempt_id")
    resolve.add_argument("--evidence",required=True)
    resolve.add_argument("--provider-stopped",action="store_true")
    resolve.add_argument("--no-submission-confirmed",action="store_true")
    assembly=sub.add_parser("assembly-inputs");assembly.add_argument("project_id")
    args=parser.parse_args()
    ledger=Ledger(args.root)
    if args.command=="create":
        result=ledger.create(_read_json(args.story))
    elif args.command=="status":
        result=ledger.status(args.project_id,quota=_read_json(args.quota,4096) if args.quota else None,
                             keyframe_ready=args.opening_approved)
    elif args.command=="reserve":
        result=ledger.reserve(args.project_id,args.bundle,quota=_read_json(args.quota,4096),
                              opening_keyframe_approved=args.opening_approved)
    elif args.command=="observe":
        result=ledger.observe(args.attempt_id,state=args.state,provider_id=args.provider_id,evidence=args.evidence)
    elif args.command=="review":
        result=ledger.review(args.attempt_id,args.receipt,visual_pass=args.visual=="pass",
                             action_pass=args.action=="pass",evidence=args.evidence)
    elif args.command=="resolve":
        result=ledger.resolve(args.attempt_id,evidence=args.evidence,provider_stopped=args.provider_stopped,
                              no_submission_confirmed=args.no_submission_confirmed)
    else:
        result=ledger.assembly_inputs(args.project_id)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
