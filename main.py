import json
import re
import time
import uuid
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
from openai import OpenAI
from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, SERVER_HOST, SERVER_PORT

app = FastAPI(title="ChatBot")

client = OpenAI(
    api_key=LLM_API_KEY,
    base_url=LLM_BASE_URL
)

SESSION_FILE = Path(__file__).parent / "sessions.json"


def load_sessions():
    if SESSION_FILE.exists():
        try:
            with open(SESSION_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_sessions():
    with open(SESSION_FILE, "w", encoding="utf-8") as f:
        json.dump(sessions, f, ensure_ascii=False, indent=2)


sessions = load_sessions()

DEFAULT_TITLE_PATTERN = re.compile(r"^新对话 \d{2}:\d{2}$")


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str


class SessionRequest(BaseModel):
    title: Optional[str] = None


@app.get("/")
async def index():
    return FileResponse("static/index.html")


@app.get("/api/sessions")
async def list_sessions():
    result = []
    for sid, data in sessions.items():
        result.append({
            "id": sid,
            "title": data["title"],
            "created_at": data["created_at"]
        })
    result.sort(key=lambda x: x["created_at"], reverse=True)
    return {"code": 200, "data": result}


@app.post("/api/sessions")
async def create_session(req: Optional[SessionRequest] = None):
    sid = str(uuid.uuid4())
    title = req.title if req and req.title else f"新对话 {time.strftime('%H:%M')}"
    sessions[sid] = {
        "title": title,
        "messages": [],
        "created_at": time.time()
    }
    save_sessions()
    return {"code": 200, "data": {"id": sid, "title": title}}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    if session_id in sessions:
        del sessions[session_id]
        save_sessions()
        return {"code": 200}
    raise HTTPException(status_code=404, detail="会话不存在")


@app.get("/api/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"code": 200, "data": sessions[session_id]["messages"]}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    session_id = req.session_id
    if not session_id or session_id not in sessions:
        session_id = str(uuid.uuid4())
        sessions[session_id] = {
            "title": f"新对话 {time.strftime('%H:%M')}",
            "messages": [],
            "created_at": time.time()
        }

    session = sessions[session_id]
    session["messages"].append({"role": "user", "content": req.message})
    save_sessions()

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=session["messages"],
            stream=True
        )

        def generate():
            full_content = ""
            try:
                for chunk in response:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta and delta.content:
                        content = delta.content
                        full_content += content
                        data = json.dumps({"code": 200, "content": content, "session_id": session_id})
                        yield f"data: {data}\n\n"
                session["messages"].append({"role": "assistant", "content": full_content})
                save_sessions()
                yield f"data: {json.dumps({'code': 200, 'done': True, 'session_id': session_id})}\n\n"

                # 智能标题生成：仅当标题仍为默认格式时触发
                current_title = sessions[session_id].get("title", "")
                if DEFAULT_TITLE_PATTERN.match(current_title):
                    try:
                        title_response = client.chat.completions.create(
                            model=LLM_MODEL,
                            messages=[
                                {"role": "system", "content": "你是一个标题生成助手。根据用户的第一条消息，生成一个不超过10个字的简短标题（纯中文，不要引号、标点或解释）。"},
                                {"role": "user", "content": req.message}
                            ],
                            stream=False,
                            max_tokens=20,
                            temperature=0.3
                        )
                        new_title = title_response.choices[0].message.content.strip()
                        # 清理可能的引号和多余空白
                        new_title = new_title.replace("《", "").replace("》", "").replace('"', "").replace("'", "").strip()
                        if len(new_title) > 10:
                            new_title = new_title[:10]
                        if new_title:
                            sessions[session_id]["title"] = new_title
                            save_sessions()
                            yield f"data: {json.dumps({'code': 200, 'title_update': new_title, 'session_id': session_id})}\n\n"
                    except Exception:
                        pass  # 标题生成失败不影响主流程
            except Exception as e:
                yield f"data: {json.dumps({'code': 500, 'msg': str(e), 'done': True, 'session_id': session_id})}\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"
            }
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


app.mount("/static", StaticFiles(directory="static"), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT)