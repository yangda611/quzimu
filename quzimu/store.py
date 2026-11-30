import json
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager


class Rejected(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Store:
    def __init__(self, path, capacity=60, owner_capacity=12):
        self.path = path
        self.capacity = capacity
        self.owner_capacity = owner_capacity
        with closing(self.connect()) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS jobs (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
                    owner TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL,
                    parent TEXT, options TEXT NOT NULL, state TEXT NOT NULL,
                    lease TEXT, info TEXT NOT NULL DEFAULT '{}', error TEXT,
                    progress REAL NOT NULL DEFAULT 0, created REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS by_queue ON jobs(kind, state, seq);
                CREATE INDEX IF NOT EXISTS by_owner ON jobs(owner, seq);
                CREATE TABLE IF NOT EXISTS service_order (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, owner TEXT,
                    UNIQUE(kind, owner)
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def write(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def decode(row):
        if row is None:
            return None
        job = dict(row)
        for key in ("options", "info"):
            job[key] = json.loads(job[key])
        return job

    def owned(self, db, owner, job_id):
        job = self.decode(db.execute("SELECT * FROM jobs WHERE owner=? AND id=?", (owner, job_id)).fetchone())
        if job is None:
            raise Rejected(404, "Job not found.")
        return job

    def _add(self, db, owner, kind, source, parent, options, state, info):
        if kind == "repair":
            original = self.owned(db, owner, parent)
            if original["state"] != "ready" or original["kind"] not in ("source", "import"):
                raise Rejected(409, "Wait for the original video to be ready.")
        if state == "queued":
            total, personal = db.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN owner=? THEN 1 END) FROM jobs "
                "WHERE kind=? AND state IN ('queued','running')", (owner, kind)
            ).fetchone()
            if total >= self.capacity or personal >= self.owner_capacity:
                raise Rejected(429, "Queue limit reached. Try again after some jobs finish.")
        job_id = secrets.token_hex(16)
        db.execute(
            "INSERT INTO jobs(id,owner,kind,source,parent,options,state,info,progress,created) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (job_id, owner, kind, source, parent, json.dumps(options), state, json.dumps(info),
             int(state == "ready"), time.time()),
        )
        return self.owned(db, owner, job_id)

    def enqueue(self, owner, kind, source, parent=None, options=None):
        with self.write() as db:
            return self._add(db, owner, kind, source, parent, options or {}, "queued", {})

    def reserve_import(self, owner, filename):
        with self.write() as db:
            total, personal = db.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN owner=? THEN 1 END) FROM jobs WHERE state='uploading'",
                (owner,),
            ).fetchone()
            if total >= 4 or personal >= 2:
                raise Rejected(429, "Upload capacity reached. Try again after an upload finishes.")
            return self._add(db, owner, "import", filename, None, {}, "uploading", {})

    def finalize_import(self, owner, job_id, info):
        with self.write() as db:
            job = self.owned(db, owner, job_id)
            if job["state"] != "uploading":
                raise Rejected(409, "Upload is no longer active.")
            db.execute("UPDATE jobs SET state='ready', info=?, progress=1 WHERE id=?", (json.dumps(info), job_id))
            return self.owned(db, owner, job_id)

    def abandon_import(self, owner, job_id):
        with self.write() as db:
            db.execute("DELETE FROM jobs WHERE owner=? AND id=? AND state='uploading'", (owner, job_id))

    def get(self, owner, job_id):
        with closing(self.connect()) as db:
            return self.owned(db, owner, job_id)

    def list(self, owner):
        with closing(self.connect()) as db:
            return [self.decode(row) for row in db.execute(
                "SELECT * FROM jobs WHERE owner=? AND state!='uploading' ORDER BY seq DESC LIMIT 150", (owner,)
            )]

    def claim(self, kind):
        with self.write() as db:
            row = db.execute(
                "SELECT j.* FROM jobs j LEFT JOIN service_order s ON s.kind=j.kind AND s.owner=j.owner "
                "WHERE j.kind=? AND j.state='queued' ORDER BY COALESCE(s.seq,0), j.seq LIMIT 1", (kind,)
            ).fetchone()
            if row is None:
                return None
            lease = secrets.token_hex(12)
            db.execute("INSERT OR REPLACE INTO service_order(kind,owner) VALUES (?,?)", (kind, row["owner"]))
            db.execute("UPDATE jobs SET state='running', lease=? WHERE id=?", (lease, row["id"]))
            return self.decode(db.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone())

    def active(self, claim):
        with closing(self.connect()) as db:
            return db.execute("SELECT 1 FROM jobs WHERE id=? AND lease=? AND state='running'",
                              (claim["id"], claim["lease"])).fetchone() is not None

    def progress(self, claim, value):
        with self.write() as db:
            db.execute("UPDATE jobs SET progress=MAX(progress,?) WHERE id=? AND lease=? AND state='running'",
                       (min(.99, value), claim["id"], claim["lease"]))

    def finish(self, claim, state, info=None, error=None):
        with self.write() as db:
            return db.execute(
                "UPDATE jobs SET state=?,info=?,error=?,progress=?,lease=NULL "
                "WHERE id=? AND lease=? AND state='running'",
                (state, json.dumps(info or {}), error, int(state == "ready"), claim["id"], claim["lease"]),
            ).rowcount == 1

    def cancel(self, owner, job_id):
        with self.write() as db:
            job = self.owned(db, owner, job_id)
            if job["state"] not in ("queued", "running"):
                raise Rejected(409, "This job can no longer be cancelled.")
            db.execute("UPDATE jobs SET state='cancelled', lease=NULL WHERE id=?", (job_id,))
            return self.owned(db, owner, job_id)

    def retry(self, owner, job_id):
        with self.write() as db:
            job = self.owned(db, owner, job_id)
            if job["state"] not in ("failed", "cancelled"):
                raise Rejected(409, "Only failed or cancelled jobs can be retried.")
            return self._add(db, owner, job["kind"], job["source"], job["parent"], job["options"], "queued", {})

    def recover(self):
        with self.write() as db:
            db.execute("DELETE FROM jobs WHERE state='uploading'")
            return db.execute(
                "UPDATE jobs SET state='queued', lease=NULL, progress=0 WHERE state='running'"
            ).rowcount
