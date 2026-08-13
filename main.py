import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

import anyio
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel

from config import (
    DB_PATH,
    DOCS_DIR,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MODEL,
    MOCK_LLM,
    SERVER_HOST,
    SERVER_PORT,
)
from rag import add_document, build_index, list_documents, search
from storage import Storage

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="ChatBot")
storage = Storage(DB_PATH)
storage.migrate_from_json(BASE_DIR / "sessions.json")

if MOCK_LLM:
    client = None
else:
    if not LLM_API_KEY:
        raise RuntimeError("缺少 LLM_API_KEY，请在 .env 中配置（参考 .env.example）")
    client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)

DEFAULT_TITLE_PATTERN = re.compile(r"^新对话\d{2}:\d{2}$")
rag_index = build_index(DOCS_DIR)


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    regenerate: bool = False
    use_rag: bool = False


class SessionRequest(BaseModel):
    title: Optional[str] = None
    system_prompt: str = ""


class DocumentRequest(BaseModel):
    filename: str
    content: str


def _mock_stream(messages):
    reply = (
        "（模拟回复）服务已正常连通，当前为 CHATBOT_MOCK_LLM=1 演示模式。"
        "你可以测试流式输出、停止生成和本地知识库功能。"
    )
    for ch in reply:
        yield SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=ch))]
        )


async def _to_async(iterator):
    """把同步迭代器转成异步，并在结束/取消时关闭它。

    Starlette 对同步生成器在客户端断连时不会主动 close，导致底层 LLM
    流继续被消费；这里显式关闭，保证中断后立刻停止并触发 finally。
    """
    _STOP = object()

    def _next_safe(it):
        # StopIteration 不能直接跨 anyio 线程边界抛回协程
        # （会被包装成 RuntimeError: coroutine raised StopIteration）
        try:
            return next(it)
        except StopIteration:
            return _STOP

    try:
        while True:
            item = await anyio.to_thread.run_sync(_next_safe, iterator)
            if item is _STOP:
                break
            yield item
    finally:
        close = getattr(iterator, "close", None)
        if close:
            close()


async def _stream_reply(response, session_id, req):
    """把 LLM 流式响应转发为 SSE 帧；客户端中断时保存已生成的部分内容。"""
    full_content = ""
    saved = False
    try:
        async for chunk in _to_async(response):
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                content = delta.content
                full_content += content
                yield (
                    "data: "
                    + json.dumps(
                        {
                            "code": 200,
                            "content": content,
                            "session_id": session_id,
                        }
                    )
                    + "\n\n"
                )
        if full_content:
            storage.append_message(session_id, "assistant", full_content)
            saved = True
        yield (
            "data: "
            + json.dumps({"code": 200, "done": True, "session_id": session_id})
            + "\n\n"
        )

        # 智能标题：仅当标题仍是默认格式时触发
        current_title = storage.get_session(session_id)["title"]
        if DEFAULT_TITLE_PATTERN.match(current_title):
            try:
                if MOCK_LLM:
                    new_title = "模拟标题"
                else:
                    title_response = client.chat.completions.create(
                        model=LLM_MODEL,
                        messages=[
                            {
                                "role": "system",
                                "content": (
                                    "你是一个标题生成助手。根据用户的第一条消息，"
                                    "生成一个不超过10个字的中文标题（不要引号、"
                                    "标点或解释）。"
                                ),
                            },
                            {"role": "user", "content": req.message},
                        ],
                        stream=False,
                        max_tokens=20,
                        temperature=0.3,
                    )
                    new_title = title_response.choices[0].message.content.strip()
                new_title = re.sub(
                    r"[「」『』\"'“”‘’：:，,。.；;！!？?（）()…—\s]",
                    "",
                    new_title,
                ).strip()
                if len(new_title) > 10:
                    new_title = new_title[:10]
                if new_title:
                    storage.set_title(session_id, new_title)
                    yield (
                        "data: "
                        + json.dumps(
                            {
                                "code": 200,
                                "title_update": new_title,
                                "session_id": session_id,
                            }
                        )
                        + "\n\n"
                    )
            except Exception:
                pass  # 标题生成失败不影响主流程
    except (GeneratorExit, anyio.get_cancelled_exc_class()):
        # 客户端中断：保留已生成的部分内容
        pass
    except Exception as e:
        yield (
            "data: "
            + json.dumps(
                {
                    "code": 500,
                    "msg": str(e),
                    "done": True,
                    "session_id": session_id,
                }
            )
            + "\n\n"
        )
    finally:
        if full_content and not saved:
            storage.append_message(session_id, "assistant", full_content)


def _build_llm_messages(session_id, user_message, use_rag):
    """组装发给模型的上下文；开启 RAG 时把命中的知识库片段注入 system 消息。"""
    session = storage.get_session(session_id)
    system_prompt = (session or {}).get("system_prompt") or ""
    if use_rag and rag_index:
        hits = search(rag_index, user_message, k=3)
        if hits:
            context = "\n\n".join(
                f"[片段{i + 1}]\n{h['text']}" for i, h in enumerate(hits)
            )
            system_prompt = (
                f"{system_prompt}\n\n【本地知识库参考内容（docs/ 目录）】\n{context}\n"
                "请优先依据知识库内容回答；若知识库内容与问题无关，可忽略。"
            ).strip()
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.extend(storage.get_messages(session_id))
    return messages


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/sessions")
def list_sessions():
    return {"code": 200, "data": storage.list_sessions()}


@app.post("/api/sessions")
def create_session(req: Optional[SessionRequest] = None):
    session = storage.create_session(
        title=req.title if req and req.title else None,
        system_prompt=req.system_prompt if req else "",
    )
    return {"code": 200, "data": session}


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    if not storage.delete_session(session_id):
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"code": 200}


@app.delete("/api/sessions/{session_id}/messages")
def truncate_messages(session_id: str, from_index: int = 0):
    if storage.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    count = storage.truncate_messages(session_id, from_index)
    return {"code": 200, "data": {"count": count}}


@app.put("/api/sessions/{session_id}/system_prompt")
def update_system_prompt(session_id: str, req: SessionRequest):
    if not storage.set_system_prompt(session_id, req.system_prompt):
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"code": 200, "data": {"system_prompt": req.system_prompt}}


@app.get("/api/sessions/{session_id}/system_prompt")
def get_system_prompt(session_id: str):
    prompt = storage.get_system_prompt(session_id)
    if prompt is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"code": 200, "data": {"system_prompt": prompt}}


@app.get("/api/sessions/{session_id}/messages")
def get_messages(session_id: str):
    if storage.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"code": 200, "data": storage.get_messages(session_id)}


@app.get("/api/documents")
def get_documents():
    docs = list_documents(DOCS_DIR)
    return {"code": 200, "data": {"count": len(docs), "documents": docs}}


@app.post("/api/documents")
def upload_document(req: DocumentRequest):
    global rag_index
    if not req.filename.strip() or not req.content.strip():
        raise HTTPException(status_code=400, detail="文件名和内容不能为空")
    rag_index = add_document(DOCS_DIR, req.filename, req.content)
    return {"code": 200, "data": {"count": len(list_documents(DOCS_DIR))}}


@app.post("/api/chat")
def chat(req: ChatRequest):
    session_id = req.session_id
    if not session_id or storage.get_session(session_id) is None:
        session_id = storage.create_session()["id"]

    if not req.regenerate:
        storage.append_message(session_id, "user", req.message)

    llm_messages = _build_llm_messages(session_id, req.message, req.use_rag)

    try:
        if MOCK_LLM:
            response = _mock_stream(llm_messages)
        else:
            response = client.chat.completions.create(
                model=LLM_MODEL, messages=llm_messages, stream=True
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return StreamingResponse(
        _stream_reply(response, session_id, req),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=SERVER_HOST, port=SERVER_PORT)
