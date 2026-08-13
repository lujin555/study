import asyncio
import json
import time
from types import SimpleNamespace

import main as main_module
from storage import Storage


class TrackedIterator:
    """包装模拟 LLM 流，记录 close() 是否被调用。"""

    def __init__(self, inner):
        self.inner = inner
        self.closed = False

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.inner)

    def close(self):
        self.closed = True
        self.inner.close()


def slow_stream():
    for part in ["你", "好", "呀"]:
        yield SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=part))]
        )
        time.sleep(0.05)
    while True:
        time.sleep(1)
        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=""))])


def test_partial_content_saved_when_client_disconnects(tmp_path):
    main_module.storage = Storage(tmp_path / "test.db")
    main_module.rag_index = None

    sid = main_module.storage.create_session()["id"]
    main_module.storage.append_message(sid, "user", "你好")
    req = main_module.ChatRequest(session_id=sid, message="你好")
    tracked = TrackedIterator(slow_stream())

    async def run():
        gen = main_module._stream_reply(tracked, sid, req)
        first_frame = await gen.__anext__()
        assert json.loads(first_frame[6:])["content"] == "你"
        await gen.aclose()

    asyncio.run(run())

    # 客户端中断后：底层流被关闭，部分内容已保存
    assert tracked.closed is True
    messages = main_module.storage.get_messages(sid)
    assistant_msgs = [m for m in messages if m["role"] == "assistant"]
    assert len(assistant_msgs) == 1
    assert assistant_msgs[0]["content"]
    assert "你好呀".startswith(assistant_msgs[0]["content"])
