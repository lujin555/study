import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class FakeCompletions:
    def __init__(self, parent):
        self.parent = parent

    def create(self, **kwargs):
        self.parent.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter(self.parent.stream_chunks)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="自动标题"))]
        )


class FakeOpenAI:
    def __init__(self, stream_chunks):
        self.stream_chunks = list(stream_chunks)
        self.calls = []
        self.chat = SimpleNamespace(completions=FakeCompletions(self))


def make_chunk(content):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content))])


@pytest.fixture
def storage(tmp_path):
    from storage import Storage

    return Storage(tmp_path / "test.db")
