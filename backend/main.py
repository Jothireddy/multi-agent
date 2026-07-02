import asyncio
import os
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from orchestrator import Orchestrator
from filewatcher import FileWatcher

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

PROJECT_PATH = os.path.expanduser("~/agent-project")
os.makedirs(PROJECT_PATH, exist_ok=True)

orchestrator = Orchestrator(PROJECT_PATH)
connected_clients: list[WebSocket] = []
file_watcher: FileWatcher = None

async def broadcast(message: dict):
    dead = []
    for ws in connected_clients:
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in connected_clients:
            connected_clients.remove(ws)

orchestrator.set_broadcast(broadcast)

class GoalRequest(BaseModel):
    goal: str

@app.on_event("startup")
async def startup():
    global file_watcher
    file_watcher = FileWatcher(PROJECT_PATH, broadcast)
    asyncio.create_task(file_watcher.watch())

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.append(websocket)
    await websocket.send_json({"type": "connected", "message": "Multi-Agent OS ready"})
    await websocket.send_json({"type": "project_path", "path": PROJECT_PATH})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in connected_clients:
            connected_clients.remove(websocket)

@app.post("/goal")
async def submit_goal(request: GoalRequest):
    asyncio.create_task(orchestrator.handle_goal(request.goal))
    return {"status": "started", "goal": request.goal}

@app.get("/status")
async def get_status():
    return orchestrator.get_status()

@app.get("/bulletin")
async def get_bulletin():
    return orchestrator.get_bulletin()

@app.get("/commands")
async def get_commands():
    return orchestrator.get_command_log()

@app.get("/files")
async def get_files():
    files = []
    ignore = {".agent_memory", ".git", "__pycache__", "node_modules"}
    for root, dirs, fs in os.walk(PROJECT_PATH):
        dirs[:] = [d for d in dirs if d not in ignore]
        for f in fs:
            if not f.startswith("."):
                full = os.path.join(root, f)
                rel = os.path.relpath(full, PROJECT_PATH)
                try:
                    size = os.path.getsize(full)
                    files.append({"path": rel, "size": size})
                except:
                    pass
    return files

@app.get("/file-content")
async def get_file_content(path: str):
    full = os.path.join(PROJECT_PATH, path)
    if not os.path.exists(full) or not full.startswith(PROJECT_PATH):
        return {"error": "not found"}
    try:
        with open(full, "r") as f:
            return {"content": f.read(5000)}
    except:
        return {"error": "binary or unreadable"}

@app.get("/")
async def root():
    frontend = os.path.join(os.path.dirname(__file__), "..", "frontend", "index.html")
    return FileResponse(frontend)

if __name__ == "__main__":
    import uvicorn
    print(f"\n🏗️  Multi-Agent OS starting...")
    print(f"📁 Project path: {PROJECT_PATH}")
    print(f"🌐 Open http://localhost:8000 in your browser\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)