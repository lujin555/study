import json
import time


def test_create_and_get_session(storage):
    session = storage.create_session()
    assert session["id"]
    assert session["title"].startswith("新对话")
    got = storage.get_session(session["id"])
    assert got["id"] == session["id"]
    assert got["messages"] == []


def test_create_session_with_custom_title_and_prompt(storage):
    session = storage.create_session(title="自定义标题", system_prompt="你是一名老师")
    assert session["title"] == "自定义标题"
    assert session["system_prompt"] == "你是一名老师"
    assert storage.get_system_prompt(session["id"]) == "你是一名老师"


def test_list_sessions_sorted_newest_first(storage):
    first = storage.create_session(title="第一个")
    time.sleep(0.002)
    second = storage.create_session(title="第二个")
    titles = [s["title"] for s in storage.list_sessions()]
    assert titles == ["第二个", "第一个"]
    assert {s["id"] for s in storage.list_sessions()} == {first["id"], second["id"]}


def test_delete_session(storage):
    session = storage.create_session()
    assert storage.delete_session(session["id"]) is True
    assert storage.get_session(session["id"]) is None
    assert storage.delete_session(session["id"]) is False


def test_append_and_get_messages_in_order(storage):
    sid = storage.create_session()["id"]
    assert storage.append_message(sid, "user", "你好") == 0
    assert storage.append_message(sid, "assistant", "你好呀") == 1
    messages = storage.get_messages(sid)
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert [m["content"] for m in messages] == ["你好", "你好呀"]


def test_truncate_messages_keeps_prefix(storage):
    sid = storage.create_session()["id"]
    for i in range(5):
        role = "user" if i % 2 == 0 else "assistant"
        storage.append_message(sid, role, f"msg{i}")
    remaining = storage.truncate_messages(sid, from_index=3)
    assert remaining == 3
    messages = storage.get_messages(sid)
    assert [m["content"] for m in messages] == ["msg0", "msg1", "msg2"]


def test_truncate_messages_all(storage):
    sid = storage.create_session()["id"]
    storage.append_message(sid, "user", "a")
    assert storage.truncate_messages(sid, from_index=0) == 0
    assert storage.get_messages(sid) == []


def test_set_title_and_system_prompt(storage):
    sid = storage.create_session()["id"]
    storage.set_title(sid, "新标题")
    assert storage.get_session(sid)["title"] == "新标题"
    storage.set_system_prompt(sid, "新的提示词")
    assert storage.get_system_prompt(sid) == "新的提示词"


def test_migrate_from_sessions_json(storage, tmp_path):
    json_path = tmp_path / "sessions.json"
    payload = {
        "sid-1": {
            "title": "旧会话",
            "system_prompt": "旧提示",
            "messages": [
                {"role": "user", "content": "旧消息"},
                {"role": "assistant", "content": "旧回复"},
            ],
            "created_at": 1000.0,
        }
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    storage.migrate_from_json(json_path)
    assert storage.get_session("sid-1")["title"] == "旧会话"
    assert storage.get_system_prompt("sid-1") == "旧提示"
    assert [m["content"] for m in storage.get_messages("sid-1")] == ["旧消息", "旧回复"]
