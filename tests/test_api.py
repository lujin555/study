import json

import pytest
from fastapi.testclient import TestClient

import main as main_module
from conftest import FakeOpenAI, make_chunk
from rag import build_index
from storage import Storage


@pytest.fixture
def client(tmp_path):
    main_module.storage = Storage(tmp_path / "test.db")
    main_module.client = FakeOpenAI(
        [
            make_chunk("你"),
            make_chunk("好"),
            make_chunk("呀"),
        ]
    )
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "sample.txt").write_text(
        "公司简介：我们是一家做人工智能的公司。", encoding="utf-8"
    )
    main_module.DOCS_DIR = str(docs)
    main_module.rag_index = build_index(str(docs))
    with TestClient(main_module.app) as c:
        yield c


def sse_frames(text):
    return [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]


def test_create_list_delete_session(client):
    r = client.post("/api/sessions", json={"title": "标题"})
    assert r.status_code == 200
    sid = r.json()["data"]["id"]
    listing = client.get("/api/sessions").json()["data"]
    assert any(s["id"] == sid for s in listing)
    assert client.delete(f"/api/sessions/{sid}").status_code == 200
    listing = client.get("/api/sessions").json()["data"]
    assert all(s["id"] != sid for s in listing)


def test_delete_missing_session_404(client):
    assert client.delete("/api/sessions/nope").status_code == 404


def test_truncate_messages_via_api(client):
    sid = client.post("/api/sessions").json()["data"]["id"]
    for i in range(4):
        client.post("/api/chat", json={"session_id": sid, "message": f"第{i}条"})
    r = client.delete(f"/api/sessions/{sid}/messages?from_index=5")
    assert r.json()["data"]["count"] == 5
    messages = client.get(f"/api/sessions/{sid}/messages").json()["data"]
    assert len(messages) == 5


def test_system_prompt_endpoints(client):
    sid = client.post("/api/sessions").json()["data"]["id"]
    r = client.put(
        f"/api/sessions/{sid}/system_prompt", json={"system_prompt": "你是老师"}
    )
    assert r.json()["data"]["system_prompt"] == "你是老师"
    got = client.get(f"/api/sessions/{sid}/system_prompt").json()["data"]
    assert got["system_prompt"] == "你是老师"


def test_chat_streams_and_persists_messages(client):
    r = client.post("/api/chat", json={"message": "你好"})
    assert r.status_code == 200
    frames = sse_frames(r.text)
    contents = "".join(f.get("content", "") for f in frames)
    assert contents == "你好呀"
    done_frames = [f for f in frames if f.get("done")]
    assert len(done_frames) == 1
    assert done_frames[0]["code"] == 200
    assert not any(f.get("code") == 500 for f in frames)
    sid = frames[-1]["session_id"]
    messages = client.get(f"/api/sessions/{sid}/messages").json()["data"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "你好"
    assert messages[1]["content"] == "你好呀"


def test_regenerate_does_not_duplicate_user_message(client):
    sid = client.post("/api/sessions").json()["data"]["id"]
    client.post("/api/chat", json={"session_id": sid, "message": "问题A"})
    client.delete(f"/api/sessions/{sid}/messages?from_index=1")
    r = client.post(
        "/api/chat", json={"session_id": sid, "message": "问题A", "regenerate": True}
    )
    assert r.status_code == 200
    messages = client.get(f"/api/sessions/{sid}/messages").json()["data"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert sum(1 for m in messages if m["role"] == "user") == 1
    assert messages[1]["content"] == "你好呀"


def test_chat_use_rag_injects_context(client):
    sid = client.post("/api/sessions").json()["data"]["id"]
    client.post(
        "/api/chat",
        json={"session_id": sid, "message": "公司是做什么的？", "use_rag": True},
    )
    calls = main_module.client.calls
    system_prompts = [
        m["content"] for m in calls[0]["messages"] if m["role"] == "system"
    ]
    assert system_prompts
    assert "知识库" in system_prompts[0]
    assert "人工智能" in system_prompts[0]


def test_chat_without_rag_has_no_context(client):
    sid = client.post("/api/sessions").json()["data"]["id"]
    client.post("/api/chat", json={"session_id": sid, "message": "你好"})
    calls = main_module.client.calls
    system_prompts = [
        m["content"] for m in calls[0]["messages"] if m["role"] == "system"
    ]
    assert system_prompts == []


def test_list_documents(client):
    r = client.get("/api/documents")
    data = r.json()["data"]
    assert data["count"] == 1
    assert data["documents"][0]["filename"] == "sample.txt"
