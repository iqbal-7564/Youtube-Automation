"""Durable, bounded, single-worker local job ledger; never stores credentials."""
from __future__ import annotations
import json, sqlite3, time, uuid
from pathlib import Path
class BusyError(RuntimeError): pass

def encode(value): return json.dumps(value,ensure_ascii=False,separators=(",",":"))
class JobStore:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.executescript("""PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,kind TEXT NOT NULL,state TEXT NOT NULL,
                created REAL NOT NULL,updated REAL NOT NULL,data TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS jobs_date ON jobs(created DESC);""")
            # Single local dashboard process is protected by a process lock.
            for id,data in db.execute("SELECT id,data FROM jobs WHERE state='running'").fetchall():
                row=json.loads(data);row.update(state="interrupted",error="Studio restarted before this job finished. Start a new job.")
                db.execute("UPDATE jobs SET state=?,updated=?,data=? WHERE id=?",("interrupted",time.time(),encode(row),id))
    def connect(self):
        db=sqlite3.connect(self.path,timeout=15)
        db.execute("PRAGMA busy_timeout=15000")
        return db
    def create(self,kind,title=""):
        now=time.time();key=uuid.uuid4().hex
        row={"id":key,"state":"running","kind":kind,"title":title[:150],"created":now,"messages":[]}
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM jobs WHERE state='running' LIMIT 1").fetchone():raise BusyError("Finish the active local job first")
            db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?)",(key,kind,"running",now,now,encode(row)))
        return row
    def get(self,key):
        with self.connect() as db:
            found=db.execute("SELECT data FROM jobs WHERE id=?",(key,)).fetchone()
        return json.loads(found[0]) if found else None
    def update(self,key,progress=None,**fields):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            found=db.execute("SELECT data FROM jobs WHERE id=?",(key,)).fetchone()
            if not found:raise KeyError(key)
            row=json.loads(found[0])
            if row["state"]!="running":raise RuntimeError("Terminal job cannot be changed")
            if progress is not None:row["messages"]=(row["messages"]+[str(progress)[:2000]])[-300:]
            row.update(fields)
            db.execute("UPDATE jobs SET state=?,updated=?,data=? WHERE id=?",(row["state"],time.time(),encode(row),key))
        return row
    def list(self,limit=30):
        with self.connect() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT data FROM jobs ORDER BY created DESC LIMIT ?",(max(1,min(limit,100)),))]

class DashboardLock:
    """OS-released exclusive lock, including on an unclean shutdown."""
    def __init__(self,path):self.path=Path(path);self.handle=None
    def __enter__(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.handle=open(self.path,"a+b")
        try:
            import os
            if os.name=="nt":
                import msvcrt
                self.handle.seek(0);self.handle.write(b"0");self.handle.flush();self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.handle.close();raise BusyError("Another local studio instance owns this project.")
        return self
    def __exit__(self,*args):
        if self.handle:self.handle.close()
