import asyncio
import os
from memory import RoleMemory
from bulletin import BulletinBoard
from command_exec import CommandExecAgent

ROLE_CONTEXTS = {
    "frontend": "You are a Frontend Agent. Create simple, working HTML/CSS/JS files. Keep files small and focused. Write the actual file content directly to disk.",
    "backend": "You are a Backend Agent. Create simple, working API files in Node.js or Python. Keep files small and focused. Write the actual file content directly to disk.",
    "database": "You are a Database Agent. Create schema SQL files and migration scripts. Keep files small and focused. Write the actual file content directly to disk.",
    "testing": "You are a Testing Agent. Create simple test files. Keep files small and focused. Write the actual file content directly to disk.",
}

async def run_claude_code_streaming(prompt: str, workdir: str, broadcast, agent: str):
    """Run claude CLI and stream output line by line."""
    os.makedirs(workdir, exist_ok=True)

    # Windows-compatible command
    cmd = ["claude", "--print", "--dangerously-skip-permissions", prompt]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=workdir
        )
    except FileNotFoundError:
        msg = "❌ 'claude' command not found. Run: npm install -g @anthropic-ai/claude-code"
        await broadcast({"type": "stream", "agent": agent, "text": msg, "is_err": True})
        return msg

    full_output = []
    heartbeat_task = None

    async def heartbeat():
        """Send a heartbeat every 10s so UI knows it's still working."""
        count = 0
        while True:
            await asyncio.sleep(10)
            count += 1
            await broadcast({
                "type": "log",
                "agent": agent,
                "message": f"⏳ Still working... ({count * 10}s elapsed)"
            })

    async def read_stdout():
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            text = line.decode(errors="replace").rstrip()
            if text:
                full_output.append(text)
                await broadcast({
                    "type": "stream",
                    "agent": agent,
                    "text": text,
                    "is_err": False
                })

    async def read_stderr():
        while True:
            line = await proc.stderr.readline()
            if not line:
                break
            text = line.decode(errors="replace").rstrip()
            if text:
                await broadcast({
                    "type": "stream",
                    "agent": agent,
                    "text": text,
                    "is_err": True
                })

    heartbeat_task = asyncio.create_task(heartbeat())

    try:
        await asyncio.wait_for(
            asyncio.gather(read_stdout(), read_stderr()),
            timeout=300  # 5 min max, but heartbeat shows progress
        )
    except asyncio.TimeoutError:
        proc.kill()
        await broadcast({
            "type": "stream",
            "agent": agent,
            "text": f"[TIMEOUT after 300s — task may be too complex]",
            "is_err": True
        })
    finally:
        if heartbeat_task:
            heartbeat_task.cancel()

    return "\n".join(full_output)


class RoleAgent:
    def __init__(self, role: str, project_path: str, bulletin: BulletinBoard, cmd_exec: CommandExecAgent):
        self.role = role
        self.project_path = project_path
        self.memory = RoleMemory(project_path, role)
        self.bulletin = bulletin
        self.cmd_exec = cmd_exec
        self.state = "idle"
        self.current_task = None

    async def run_task(self, task: str, broadcast) -> str:
        self.state = "working"
        self.current_task = task
        await broadcast({"type": "agent_state", "agent": self.role, "state": "working", "task": task})

        mem_summary = self.memory.summary()
        pending = self.bulletin.get_pending(self.role)
        inbox = "\n".join([f"From {p['from']}: {p['content']}" for p in pending]) or "Empty"
        for p in pending:
            self.bulletin.mark_done(p["id"])

        role_context = ROLE_CONTEXTS.get(self.role, f"You are the {self.role} agent.")

        # Keep prompt SHORT so Claude Code responds faster
        full_prompt = f"""{role_context}

Project directory: {self.project_path}

Memory: {mem_summary[:500]}

Inbox: {inbox[:300]}

Task: {task}

Rules:
- Create ONLY the files needed for this specific task
- Keep each file under 100 lines
- Use CMD: prefix for any shell commands
- Use LEARNED: prefix for things to remember
- Use HANDOFF to <agent>: for follow-up tasks to other agents
- Do NOT install packages unless absolutely required"""

        await broadcast({"type": "log", "agent": self.role, "message": f"🚀 Starting: {task[:80]}"})
        await broadcast({"type": "log", "agent": self.role, "message": "🤖 Claude Code running..."})

        output = await run_claude_code_streaming(full_prompt, self.project_path, broadcast, self.role)

        # Parse structured lines
        for line in output.split("\n"):
            line = line.strip()
            if line.startswith("CMD:"):
                cmd = line[4:].strip()
                await broadcast({"type": "log", "agent": self.role, "message": f"⚡ CMD: {cmd}"})
                result = await self.cmd_exec.run(cmd, self.role)
                await broadcast({
                    "type": "command",
                    "agent": self.role,
                    "cmd": cmd,
                    "result": result["status"],
                    "output": result["output"]
                })
            elif line.startswith("LEARNED:"):
                learned = line[8:].strip()
                self.memory.save("task_learning", learned)
                await broadcast({"type": "log", "agent": self.role, "message": f"💾 {learned[:100]}"})
            elif line.startswith("HANDOFF to "):
                rest = line[11:]
                if ":" in rest:
                    target, content = rest.split(":", 1)
                    target = target.strip().lower()
                    self.bulletin.post(self.role, target, content.strip())
                    await broadcast({"type": "handoff", "from": self.role, "to": target, "content": content.strip()})
                    await broadcast({"type": "log", "agent": self.role, "message": f"📨 → {target}"})

        self.memory.save("completed_task", task)
        self.state = "done"
        await broadcast({"type": "agent_state", "agent": self.role, "state": "done", "task": task})
        await asyncio.sleep(2)
        self.state = "idle"
        self.current_task = None
        await broadcast({"type": "agent_state", "agent": self.role, "state": "idle", "task": None})
        return output