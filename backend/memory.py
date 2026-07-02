import sqlite3
import os
from datetime import datetime

class RoleMemory:
    def __init__(self, project_path: str, role: str):
        self.role = role
        self.db_path = os.path.join(project_path, ".agent_memory", f"{role}.db")
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT,
                content TEXT,
                created_at TEXT
            )
        """)
        conn.commit()
        conn.close()

    def load(self) -> list:
        conn = sqlite3.connect(self.db_path)
        rows = conn.execute(
            "SELECT category, content, created_at FROM memories ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
        conn.close()
        return [{"category": r[0], "content": r[1], "created_at": r[2]} for r in rows]

    def save(self, category: str, content: str):
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO memories (category, content, created_at) VALUES (?, ?, ?)",
            (category, content, datetime.now().isoformat())
        )
        conn.commit()
        conn.close()

    def summary(self) -> str:
        memories = self.load()
        if not memories:
            return f"No prior memory for {self.role} agent."
        return "\n".join([f"[{m['category']}] {m['content']}" for m in memories])