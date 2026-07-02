import asyncio
import concurrent.futures
from agents import RoleAgent, run_claude_code_streaming
from bulletin import BulletinBoard
from command_exec import CommandExecAgent

executor = concurrent.futures.ThreadPoolExecutor(max_workers=6)

class Orchestrator:
    def __init__(self, project_path: str):
        self.project_path = project_path
        self.bulletin = BulletinBoard(project_path)
        self.cmd_exec = CommandExecAgent(project_path)
        self.agents = {
            role: RoleAgent(role, project_path, self.bulletin, self.cmd_exec)
            for role in ["frontend", "backend", "database", "testing"]
        }
        self.broadcast = None

    def set_broadcast(self, fn):
        self.broadcast = fn

    async def handle_goal(self, goal: str) -> dict:
        await self.broadcast({"type": "log", "agent": "orchestrator", "message": f"🎯 Goal: {goal}"})
        await self.broadcast({"type": "agent_state", "agent": "orchestrator", "state": "working", "task": goal})

        decompose_prompt = f"""You are the Company Mayor. Break this goal into tasks for specialized agents.

Goal: {goal}

Agents: frontend (UI/HTML/CSS), backend (API/auth/server), database (schema/SQL), testing (tests/QA)

Respond in EXACTLY this format, nothing else, no extra text:
FRONTEND: <specific task or SKIP>
BACKEND: <specific task or SKIP>
DATABASE: <specific task or SKIP>
TESTING: <specific task or SKIP>"""

        await self.broadcast({"type": "log", "agent": "orchestrator", "message": "🧠 Decomposing goal..."})
        response = await run_claude_code_streaming(decompose_prompt, self.project_path, self.broadcast, "orchestrator")

        tasks = {}
        for line in response.strip().split("\n"):
            line = line.strip()
            for key, role in [("FRONTEND:", "frontend"), ("BACKEND:", "backend"), ("DATABASE:", "database"), ("TESTING:", "testing")]:
                if line.startswith(key):
                    task = line[len(key):].strip()
                    if task and task.upper() != "SKIP":
                        tasks[role] = task

        await self.broadcast({"type": "log", "agent": "orchestrator", "message": f"📋 Firing all agents simultaneously: {list(tasks.keys())}"})
        await self.broadcast({"type": "agent_state", "agent": "orchestrator", "state": "idle", "task": None})

        if not tasks:
            await self.broadcast({"type": "log", "agent": "orchestrator", "message": "❌ No tasks parsed. Try rephrasing your goal."})
            await self.broadcast({"type": "goal_complete"})
            return {}

        # Mark ALL agents as working immediately before any of them start
        for role in tasks:
            await self.broadcast({"type": "agent_state", "agent": role, "state": "working", "task": tasks[role]})
            await self.broadcast({"type": "log", "agent": role, "message": f"🚀 Task assigned: {tasks[role][:80]}"})

        # Run ALL agents in parallel using threads so they don't block each other
        loop = asyncio.get_event_loop()

        async def run_in_thread(role, task):
            """Each agent runs in its own thread — truly parallel."""
            agent = self.agents[role]
            agent.state = "working"
            agent.current_task = task

            def blocking_run():
                # Create a new event loop for this thread
                new_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(new_loop)
                try:
                    return new_loop.run_until_complete(
                        agent.run_task(task, self.broadcast)
                    )
                finally:
                    new_loop.close()

            return await loop.run_in_executor(executor, blocking_run)

        # Fire all at the same time — no waiting
        await asyncio.gather(*[
            run_in_thread(role, task)
            for role, task in tasks.items()
        ])

        await self.broadcast({"type": "log", "agent": "orchestrator", "message": "✅ All agents done!"})
        await self.broadcast({"type": "goal_complete"})
        return {"tasks": tasks}

    def get_status(self) -> dict:
        return {
            role: {"state": agent.state, "task": agent.current_task}
            for role, agent in self.agents.items()
        }

    def get_bulletin(self) -> list:
        return self.bulletin.all_posts()

    def get_command_log(self) -> list:
        return self.cmd_exec.log[-30:]