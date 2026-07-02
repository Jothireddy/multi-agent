import sqlite3
import os
from datetime import datetime

class BulletinBoard:
    def __init__(self, project_path: str):
        self.db_path = os.path.join(project_path, ".agent_memory", "bulletin.db")
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_agent TEXT,
                to_agent TEXT,
                content TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT
            )
        """)
        conn.commit()
        conn.close()

    def post(self, from_agent: str, to_agent: str, content: str) -> int:
        conn = sqlite3.connect(self.db_path)
        cur = conn.execute(
            "INSERT INTO posts (from_agent, to_agent, content, created_at) VALUES (?, ?, ?, ?)",
            (from_agent, to_agent, content, datetime.now().isoformat())
        )
        post_id = cur.lastrowid
        conn.commit()
        conn.close()
        return post_id

    def get_pending(self, agent: str) -> list:
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT id, from_agent, content FROM posts WHERE to_agent=? AND status='pending'",
            (agent,)
        ).fetchall()
        conn.close()
        return [{"id": r[0], "from": r[1], "content": r[2]} for r in rows]

    def mark_done(self, post_id: int):
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE posts SET status='done' WHERE id=?", (post_id,))
        conn.commit()
        conn.close()

    def all_posts(self) -> list:
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT from_agent, to_agent, content, status, created_at FROM posts ORDER BY created_at DESC LIMIT 30"
        ).fetchall()
        conn.close()
        return [{"from": r[0], "to": r[1], "content": r[2], "status": r[3], "time": r[4]} for r in rows]