import asyncio
import os

ALLOWED = [
    "ls", "pwd", "echo", "cat", "mkdir", "touch",
    "npm", "node", "python", "python3", "pip",
    "git", "find", "grep", "cp", "mv", "head", "tail"
]

BLOCKED = ["rm -rf", "sudo", "shutdown", "reboot", "mkfs", "dd", "format"]

class CommandExecAgent:
    def __init__(self, workdir: str):
        self.workdir = workdir
        self.log = []

    def is_allowed(self, cmd: str) -> tuple:
        for blocked in BLOCKED:
            if blocked in cmd:
                return False, f"Blocked: '{blocked}' not allowed"
        cmd_base = cmd.strip().split()[0] if cmd.strip() else ""
        if cmd_base not in ALLOWED:
            return False, f"'{cmd_base}' not in whitelist"
        return True, "ok"

    async def run(self, cmd: str, agent: str) -> dict:
        allowed, reason = self.is_allowed(cmd)
        entry = {"agent": agent, "cmd": cmd, "allowed": allowed}
        if not allowed:
            entry["output"] = reason
            entry["status"] = "blocked"
            self.log.append(entry)
            return entry
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.workdir
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            entry["output"] = (stdout.decode() or stderr.decode()).strip()
            entry["status"] = "success" if proc.returncode == 0 else "error"
        except asyncio.TimeoutError:
            entry["output"] = "Timed out after 30s"
            entry["status"] = "timeout"
        except Exception as e:
            entry["output"] = str(e)
            entry["status"] = "error"
        self.log.append(entry)
        return entry