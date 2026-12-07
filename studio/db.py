"""Tiny SQLite store for projects and background jobs. Project files live in DATA_DIR/projects/<id>/."""
import json
import sqlite3
import threading
import time

from . import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'leader',      -- 'leader' or 'team'
  leader TEXT,
  status TEXT NOT NULL DEFAULT 'new',
  error TEXT,
  created REAL NOT NULL,
  updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL,
  kind TEXT NOT NULL,                        -- 'extract', 'script', 'render'
  status TEXT NOT NULL DEFAULT 'queued',     -- queued, running, done, failed
  message TEXT,
  params TEXT,
  created REAL NOT NULL,
  finished REAL
);
CREATE TABLE IF NOT EXISTS videos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER NOT NULL,
  version INTEGER NOT NULL,
  filename TEXT NOT NULL,
  duration REAL,
  mock_voice INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL
);
"""


def connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DATA_DIR / "studio.db", timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def init():
    with connect() as c:
        c.executescript(SCHEMA)


def q(sql, args=(), one=False):
    with _lock, connect() as c:
        cur = c.execute(sql, args)
        rows = cur.fetchall()
        c.commit()
        if sql.lstrip().upper().startswith("INSERT"):
            return cur.lastrowid
        return (rows[0] if rows else None) if one else rows


def project_dir(pid):
    d = config.DATA_DIR / "projects" / str(pid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def set_status(pid, status, error=None):
    q("UPDATE projects SET status=?, error=?, updated=? WHERE id=?", (status, error, time.time(), pid))


def read_json(pid, name, default=None):
    p = project_dir(pid) / name
    return json.loads(p.read_text()) if p.exists() else default


def write_json(pid, name, data):
    (project_dir(pid) / name).write_text(json.dumps(data, indent=1, ensure_ascii=False))
