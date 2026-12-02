import json
import re
import secrets
import sqlite3
import time
from collections import defaultdict
from contextlib import closing, contextmanager


AVATAR_COLORS = (
    "#0d7a5f",
    "#2563eb",
    "#7c3aed",
    "#0891b2",
    "#d97706",
    "#db2777",
    "#4f46e5",
    "#059669",
    "#dc2626",
    "#475569",
)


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
                    progress REAL NOT NULL DEFAULT 0, created REAL NOT NULL,
                    note TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS by_queue ON jobs(kind, state, seq);
                CREATE INDEX IF NOT EXISTS by_owner ON jobs(owner, seq);
                CREATE TABLE IF NOT EXISTS service_order (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, owner TEXT,
                    UNIQUE(kind, owner)
                );
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    color TEXT NOT NULL DEFAULT '#0d7a5f',
                    default_watermark TEXT NOT NULL DEFAULT '',
                    created REAL NOT NULL,
                    last_seen REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)").fetchall()}
            if "note" not in columns:
                db.execute("ALTER TABLE jobs ADD COLUMN note TEXT NOT NULL DEFAULT ''")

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
        job.setdefault("note", "")
        return job

    @staticmethod
    def _clean_name(value):
        cleaned = re.sub(r"\s+", " ", (value or "").strip())
        if not cleaned or len(cleaned) > 24:
            raise Rejected(422, "请输入 1~24 个字符的成员姓名。")
        return cleaned

    def get_setting(self, key, default=None):
        with closing(self.connect()) as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return json.loads(row["value"]) if row is not None else default

    def set_setting(self, key, value):
        with self.write() as db:
            db.execute(
                "INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)",
                (key, json.dumps(value)),
            )

    def get_profile(self, profile_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            return dict(row) if row is not None else None

    def list_profiles(self):
        with closing(self.connect()) as db:
            rows = db.execute(
                """
                SELECT p.*,
                       COUNT(CASE WHEN j.state != 'uploading' THEN 1 END) AS total_jobs,
                       COUNT(CASE WHEN j.state IN ('queued', 'running') THEN 1 END) AS active_jobs,
                       COUNT(CASE WHEN j.state = 'ready' THEN 1 END) AS ready_jobs
                FROM profiles p
                LEFT JOIN jobs j ON j.owner = p.id
                GROUP BY p.id
                ORDER BY p.last_seen DESC, p.created ASC
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def create_or_claim_profile(self, name, current_owner=None):
        clean = self._clean_name(name)
        now = time.time()
        with self.write() as db:
            existing = db.execute("SELECT * FROM profiles WHERE name=? COLLATE NOCASE", (clean,)).fetchone()
            if existing is not None:
                db.execute("UPDATE profiles SET last_seen=? WHERE id=?", (now, existing["id"]))
                return dict(db.execute("SELECT * FROM profiles WHERE id=?", (existing["id"],)).fetchone())
            profile_id = None
            if current_owner and re.fullmatch(r"[a-f0-9]{64}", current_owner):
                taken = db.execute("SELECT 1 FROM profiles WHERE id=?", (current_owner,)).fetchone()
                if taken is None:
                    profile_id = current_owner
            if not profile_id:
                profile_id = secrets.token_hex(32)
            count = db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            color = AVATAR_COLORS[count % len(AVATAR_COLORS)]
            db.execute(
                "INSERT INTO profiles(id, name, color, default_watermark, created, last_seen) VALUES (?,?,?,?,?,?)",
                (profile_id, clean, color, f"@{clean}", now, now),
            )
            return dict(db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone())

    def select_profile(self, profile_id):
        now = time.time()
        with self.write() as db:
            row = db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            if row is None:
                raise Rejected(404, "未找到该成员工作区。")
            db.execute("UPDATE profiles SET last_seen=? WHERE id=?", (now, profile_id))
            return dict(db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone())

    def update_profile(self, profile_id, name=None, default_watermark=None):
        now = time.time()
        with self.write() as db:
            row = db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
            if row is None:
                raise Rejected(404, "未找到当前成员信息。")
            next_name = row["name"]
            if name is not None:
                next_name = self._clean_name(name)
                clash = db.execute(
                    "SELECT 1 FROM profiles WHERE name=? COLLATE NOCASE AND id!=?",
                    (next_name, profile_id),
                ).fetchone()
                if clash is not None:
                    raise Rejected(409, "该姓名已被其他成员使用，请换一个昵称。")
            next_wm = row["default_watermark"] if default_watermark is None else default_watermark.strip()[:40]
            db.execute(
                "UPDATE profiles SET name=?, default_watermark=?, last_seen=? WHERE id=?",
                (next_name, next_wm, now, profile_id),
            )
            return dict(db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone())

    def owned(self, db, owner, job_id):
        job = self.decode(db.execute("SELECT * FROM jobs WHERE owner=? AND id=?", (owner, job_id)).fetchone())
        if job is None:
            raise Rejected(404, "Job not found.")
        return job

    def _add(self, db, owner, kind, source, parent, options, state, info, note=None):
        inherited_note = ""
        if kind == "repair":
            original = self.owned(db, owner, parent)
            if original["state"] != "ready" or original["kind"] not in ("source", "import"):
                raise Rejected(409, "Wait for the original video to be ready.")
            inherited_note = original.get("note", "")
        elif kind == "dedup":
            original = self.owned(db, owner, parent)
            if original["state"] != "ready" or original["kind"] not in ("repair", "source", "import"):
                raise Rejected(409, "Wait for the video to be ready.")
            inherited_note = original.get("note", "")
        if state == "queued":
            total, personal = db.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN owner=? THEN 1 END) FROM jobs "
                "WHERE kind=? AND state IN ('queued','running')", (owner, kind)
            ).fetchone()
            if total >= self.capacity or personal >= self.owner_capacity:
                raise Rejected(429, "Queue limit reached. Try again after some jobs finish.")
        job_id = secrets.token_hex(16)
        final_note = (inherited_note if note is None else note).strip()[:120]
        db.execute(
            "INSERT INTO jobs(id,owner,kind,source,parent,options,state,info,progress,created,note) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (job_id, owner, kind, source, parent, json.dumps(options), state, json.dumps(info),
             int(state == "ready"), time.time(), final_note),
        )
        return self.owned(db, owner, job_id)

    def enqueue(self, owner, kind, source, parent=None, options=None, note=None):
        with self.write() as db:
            return self._add(db, owner, kind, source, parent, options or {}, "queued", {}, note=note)

    def reserve_import(self, owner, filename, note=""):
        with self.write() as db:
            total, personal = db.execute(
                "SELECT COUNT(*), COUNT(CASE WHEN owner=? THEN 1 END) FROM jobs WHERE state='uploading'",
                (owner,),
            ).fetchone()
            if total >= 4 or personal >= 2:
                raise Rejected(429, "Upload capacity reached. Try again after an upload finishes.")
            return self._add(db, owner, "import", filename, None, {}, "uploading", {}, note=note)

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

    def update_note(self, owner, job_id, note):
        clean = (note or "").strip()[:120]
        with self.write() as db:
            self.owned(db, owner, job_id)
            db.execute("UPDATE jobs SET note=? WHERE owner=? AND id=?", (clean, owner, job_id))
            return self.owned(db, owner, job_id)

    def delete(self, owner, job_id):
        with self.write() as db:
            job = self.owned(db, owner, job_id)
            if job["state"] == "running":
                raise Rejected(409, "正在处理中的任务无法删除，请先取消。")
            db.execute("DELETE FROM jobs WHERE owner=? AND id=?", (owner, job_id))
            return job

    @staticmethod
    def _queue_ranks(db):
        """Return {job_id: (position_1based, ahead_count)} for every queued job respecting round-robin order."""
        ranks = {}
        for kind in ("source", "repair", "dedup"):
            running = db.execute(
                "SELECT COUNT(*) FROM jobs WHERE kind=? AND state='running'", (kind,)
            ).fetchone()[0]
            rows = db.execute(
                """
                SELECT j.id, j.owner, COALESCE(s.seq, 0) AS owner_order, j.seq
                FROM jobs j
                LEFT JOIN service_order s ON s.kind=j.kind AND s.owner=j.owner
                WHERE j.kind=? AND j.state='queued'
                ORDER BY owner_order ASC, j.seq ASC
                """,
                (kind,),
            ).fetchall()
            # Simulate fair round-robin service order across owners
            buckets = defaultdict(list)
            owner_ring = []
            for row in rows:
                if row["owner"] not in buckets:
                    owner_ring.append(row["owner"])
                buckets[row["owner"]].append(row["id"])
            ordered = []
            while owner_ring:
                next_ring = []
                for own in owner_ring:
                    q = buckets[own]
                    ordered.append(q.pop(0))
                    if q:
                        next_ring.append(own)
                owner_ring = next_ring
            for idx, jid in enumerate(ordered, start=1):
                ranks[jid] = (idx, running + idx - 1)
        return ranks

    def list(self, owner):
        with closing(self.connect()) as db:
            rows = [self.decode(row) for row in db.execute(
                "SELECT * FROM jobs WHERE owner=? AND state!='uploading' ORDER BY seq DESC LIMIT 200", (owner,)
            )]
            ranks = self._queue_ranks(db)
            dedup_counts = dict(db.execute(
                "SELECT parent, COUNT(*) FROM jobs WHERE owner=? AND kind='dedup' AND state!='cancelled' GROUP BY parent",
                (owner,),
            ).fetchall())
            for job in rows:
                if job["state"] == "queued" and job["id"] in ranks:
                    pos, ahead = ranks[job["id"]]
                    job["queue_position"] = pos
                    job["queue_ahead"] = ahead
                else:
                    job["queue_position"] = None
                    job["queue_ahead"] = 0
                if job["kind"] in ("repair", "source", "import"):
                    job["dedup_count"] = dedup_counts.get(job["id"], 0)
            return rows

    def team_monitor(self, current_owner=None, worker_caps=None):
        caps = worker_caps or {}
        with closing(self.connect()) as db:
            profiles = {
                row["id"]: dict(row)
                for row in db.execute("SELECT id, name, color, last_seen FROM profiles").fetchall()
            }
            ranks = self._queue_ranks(db)
            channels = {}
            for kind, default_workers in (("source", 2), ("repair", 1), ("dedup", 2)):
                capacity_workers = caps.get(kind, default_workers)
                active_rows = db.execute(
                    "SELECT id, owner, kind, state, progress, created FROM jobs "
                    "WHERE kind=? AND state IN ('running', 'queued') ORDER BY CASE state WHEN 'running' THEN 0 ELSE 1 END, seq ASC",
                    (kind,),
                ).fetchall()
                items = []
                running_count = 0
                queued_count = 0
                for row in active_rows:
                    if row["state"] == "running":
                        running_count += 1
                    else:
                        queued_count += 1
                    prof = profiles.get(row["owner"])
                    pos, ahead = ranks.get(row["id"], (None, 0))
                    items.append({
                        "id": row["id"],
                        "kind": row["kind"],
                        "state": row["state"],
                        "progress": row["progress"],
                        "created": row["created"],
                        "owner_name": prof["name"] if prof else f"访客-{row['owner'][:4]}",
                        "owner_color": prof["color"] if prof else "#64748b",
                        "is_mine": row["owner"] == current_owner,
                        "queue_position": pos,
                        "queue_ahead": ahead,
                    })
                items.sort(key=lambda x: (0 if x["state"] == "running" else 1, x["queue_position"] or 9999, x["created"]))
                channels[kind] = {
                    "running": running_count,
                    "queued": queued_count,
                    "workers": capacity_workers,
                    "items": items,
                }
            today_start = time.time() - 86400
            today_done = db.execute(
                "SELECT COUNT(*) FROM jobs WHERE state='ready' AND created>=?", (today_start,)
            ).fetchone()[0]
            members = self.list_profiles()
            return {
                "channels": channels,
                "today_done": today_done,
                "members": members,
            }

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
            return self._add(db, owner, job["kind"], job["source"], job["parent"], job["options"], "queued", {},
                             note=job.get("note", ""))

    def recover(self):
        with self.write() as db:
            db.execute("DELETE FROM jobs WHERE state='uploading'")
            return db.execute(
                "UPDATE jobs SET state='queued', lease=NULL, progress=0 WHERE state='running'"
            ).rowcount
