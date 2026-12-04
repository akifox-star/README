import datetime as dt
import json
import sqlite3


class DB:
    def __init__(self, path="agent.db"):
        self.c = sqlite3.connect(path)
        self.c.execute("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, title, company, location, url,
            apply_email, score INT, status, out_dir, notes, updated, salary INT DEFAULT 0, priority REAL DEFAULT 0)""")

    def has(self, jid):
        return self.c.execute("SELECT 1 FROM jobs WHERE id=?", (jid,)).fetchone() is not None

    def upsert(self, job, status, out_dir="", notes=""):
        self.c.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (job.id, job.title, job.company, job.location, job.url, job.apply_email, job.score,
                        status, out_dir, json.dumps(notes) if not isinstance(notes, str) else notes,
                        dt.datetime.now().isoformat(timespec="seconds"), job.salary, job.priority))
        self.c.commit()

    def set_status(self, jid, status):
        self.c.execute("UPDATE jobs SET status=?, updated=? WHERE id=?",
                       (status, dt.datetime.now().isoformat(timespec="seconds"), jid))
        self.c.commit()

    def rows(self, status):
        self.c.row_factory = sqlite3.Row
        r = self.c.execute("SELECT * FROM jobs WHERE status=? ORDER BY priority DESC", (status,)).fetchall()
        self.c.row_factory = None
        return r

    def sent_today(self):
        d = dt.date.today().isoformat()
        return self.c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('sent','applied') AND updated LIKE ?",
                              (d + "%",)).fetchone()[0]
