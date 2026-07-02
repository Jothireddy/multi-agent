import asyncio
import os
import time

IGNORE = {".agent_memory", ".git", "__pycache__", "node_modules", ".DS_Store"}

class FileWatcher:
    def __init__(self, project_path: str, broadcast):
        self.project_path = project_path
        self.broadcast = broadcast
        self.seen = {}
        self.running = False

    def _scan(self) -> dict:
        result = {}
        for root, dirs, files in os.walk(self.project_path):
            dirs[:] = [d for d in dirs if d not in IGNORE]
            for f in files:
                if f.startswith("."):
                    continue
                full = os.path.join(root, f)
                try:
                    stat = os.stat(full)
                    rel = os.path.relpath(full, self.project_path)
                    result[rel] = {"mtime": stat.st_mtime, "size": stat.st_size}
                except:
                    pass
        return result

    async def watch(self):
        self.running = True
        self.seen = self._scan()
        while self.running:
            await asyncio.sleep(1)
            current = self._scan()
            for path, info in current.items():
                if path not in self.seen:
                    await self.broadcast({
                        "type": "file_created",
                        "path": path,
                        "size": info["size"]
                    })
                elif info["mtime"] != self.seen[path]["mtime"]:
                    await self.broadcast({
                        "type": "file_changed",
                        "path": path,
                        "size": info["size"]
                    })
            self.seen = current

            # send folder snapshot every 3 seconds
            if int(time.time()) % 3 == 0:
                await self.broadcast({
                    "type": "folder_snapshot",
                    "files": [
                        {"path": p, "size": v["size"]}
                        for p, v in current.items()
                    ]
                })

    def stop(self):
        self.running = False