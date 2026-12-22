"""用假的伺服器測試 AI 聊天，不會真的連上網路或花錢。"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from partner import ai
from partner.store import Settings


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            fake.request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(fake.status)
            self.send_header("Content-Type", "text/event-stream" if fake.status == 200 else "application/json")
            self.end_headers()
            self.wfile.write(fake.body.encode())

        def log_message(self, *_):
            pass

    fake = HTTPServer(("127.0.0.1", 0), Handler)
    fake.status, fake.url = 200, f"http://127.0.0.1:{fake.server_port}"
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    yield fake
    fake.shutdown()


def claude_events(text, stop="end_turn"):
    events = [
        {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        *({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": t}} for t in text),
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 2}},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


HELLO = [{"role": "user", "content": "嗨"}]


def test_claude(server):
    server.body = claude_events(["你", "好"])
    assert list(ai._claude("k", "claude-opus-5-6", "個性", HELLO, server.url)) == ["你", "好"]
    assert server.request["system"] == "個性" and server.request["fallbacks"] == "default"
    server.body = claude_events([], stop="refusal")
    with pytest.raises(ai.ChatFailed, match="沒辦法回答"):
        list(ai._claude("k", "claude-opus-5-6", "個性", HELLO, server.url))
    server.status, server.body = 401, '{"type":"error","error":{"type":"authentication_error","message":"x"}}'
    with pytest.raises(ai.ChatFailed, match="金鑰無效"):
        list(ai._claude("k", "claude-opus-5-6", "個性", HELLO, server.url))


def test_openai_compatible(server):
    chunk = {"id": "1", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [{"index": 0, "delta": {"content": "你好"}, "finish_reason": None}]}
    server.body = f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n"
    settings = Settings(ai_provider="openai", ai_url=server.url, ai_persona="個性")
    assert not ai.is_ready(settings)
    settings.ai_models["openai"] = "m"
    assert ai.is_ready(settings)
    assert list(ai.stream_reply(settings, HELLO)) == ["你好"]
    assert server.request["messages"][0] == {"role": "system", "content": "個性"}


def test_history_starts_with_user():
    chat = [{"role": r, "content": str(i)} for i in range(30) for r in ("user", "assistant")]
    messages = ai.recent(chat[:-1])
    assert messages[0]["role"] == "user" and len(messages) <= ai.HISTORY
