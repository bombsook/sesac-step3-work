import asyncio
import json
import shutil
import socket
import sys
import threading
import time
from contextlib import closing
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
from pydantic import SecretStr

from app.agents import idol_agent, image_generator
from app.agents.idol_agent import build_agent
from app.api.chat import router
from app.core.config import settings
from app.core.security import hash_token
from app.db import messages, tokens, users
from app.db.init_db import connect_db, initialize_db
from app.services import chat


@pytest.fixture(autouse=True)
def windows_test_socketpair(monkeypatch):
    # This PC intermittently raises WinError 10014 even for a bare IPv4
    # socket.listen(). Isolate tests via IPv6 loopback; never patch the app.
    if sys.platform == "win32":
        original = socket.socketpair

        def ipv6_socketpair(family=socket.AF_INET6, type=socket.SOCK_STREAM, proto=0):
            return original(family, type, proto)

        monkeypatch.setattr(socket, "socketpair", ipv6_socketpair)


class ScriptedAgent:
    """Replace external model calls, keeping HTTP, service and SQLite real."""

    def __init__(self, mode="greeting"):
        self.mode = mode
        self.started = threading.Event()
        self.release = threading.Event()

    async def astream_events(self, inputs, *, context, version):
        yield {"event": "on_chain_start", "run_id": "root", "parent_ids": []}
        if self.mode in {"schedule", "photo"}:
            name = "find_schedule" if self.mode == "schedule" else "send_photo"
            yield {"event": "on_tool_start", "name": name}
        if self.mode == "photo":
            self.started.set()
            while not self.release.is_set():
                await asyncio.sleep(0.01)
            context.photo_url = "/photos/test-only.png"
        if self.mode == "failure":
            raise RuntimeError("external model failed")
        if self.mode == "empty":
            yield {"event": "on_chain_end", "parent_ids": [], "data": {"output": {"messages": [AIMessage(content="")]}}}
            return
        # Tool arguments and reasoning must not be exposed as answer text.
        for content in ["안녕! ", [{"type": "reasoning", "reasoning": "hidden"}, {"type": "text", "text": "반가워!"}]]:
            yield {"event": "on_chat_model_stream", "metadata": {"langgraph_node": "model"},
                   "data": {"chunk": AIMessageChunk(content=content)}}
        if self.mode == "partial_failure":
            raise TimeoutError("model timed out after partial text")
        yield {"event": "on_chain_end", "run_id": "root", "parent_ids": [],
               "data": {"output": {"messages": [AIMessage(content="안녕! 반가워!")]}}}

    def invoke(self, inputs, *, context):
        return {"messages": [AIMessage(content="기존 답변")]}


@pytest.fixture
def setup_app(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "data"
    shutil.copytree(source, tmp_path / "data", ignore=shutil.ignore_patterns("profiles"))
    monkeypatch.setattr(settings, "base_dir", tmp_path)
    initialize_db()
    with closing(connect_db(settings.db_path)) as db:
        users.create(db, "test-fan", "unused-hash", "테스트팬")
        # Fan IDs 2 and 48 collide under the old hash((fan, 1)) % 64 scheme.
        first = db.execute("SELECT user_number FROM users WHERE username='test-fan'").fetchone()[0]
        with db:
            db.execute("INSERT INTO users VALUES (48, 'other-fan', 'unused', '다른팬', 'fan')")
        tokens.create(db, hash_token("test-token"), first, time.time() + 3600)
        tokens.create(db, hash_token("other-token"), 48, time.time() + 3600)
        tokens.create(db, hash_token("expired-token"), first, time.time() - 1)
    agent = ScriptedAgent()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[build_agent] = lambda: agent
    return app, agent, first


def parse_events(response):
    result = []
    for frame in response.text.replace("\r\n", "\n").split("\n\n"):
        fields = dict(line.split(":", 1) for line in frame.splitlines() if line and not line.startswith(":"))
        if "event" in fields:
            result.append((fields["event"].strip(), json.loads(fields["data"])))
    return result


def send(client, message="안녕", token="test-token", idol="1"):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post(f"/idols/{idol}/messages/stream", headers=headers, json={"message": message})


@pytest.mark.parametrize("mode,status", [("greeting", None), ("schedule", "일정을 찾고 있습니다"), ("photo", "사진을 그리고 있습니다")])
def test_stream_events_and_saved_exchange(setup_app, mode, status):
    app, agent, fan = setup_app
    agent.mode = mode
    agent.release.set()
    with TestClient(app) as client:
        response = send(client)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    expected = [("delta", {"text": "안녕! "}), ("delta", {"text": "반가워!"}),
                ("done", {"photo_url": "/photos/test-only.png" if mode == "photo" else None})]
    if status:
        expected.insert(0, ("status", {"message": status}))
    assert parse_events(response) == expected
    with closing(connect_db(settings.db_path)) as db:
        rows = messages.history(db, fan, 1)
    assert [row["content"] for row in rows] == ["안녕", "안녕! 반가워!"]
    assert rows[-1]["photo_url"] == expected[-1][1]["photo_url"]


@pytest.mark.parametrize("token,idol,message,code", [
    (None, "1", "안녕", 401), ("bad-token", "1", "안녕", 401),
    ("expired-token", "1", "안녕", 401), ("test-token", "99999", "안녕", 404),
    ("test-token", "0", "안녕", 422), ("test-token", "abc", "안녕", 422),
    ("test-token", "1", "", 422), ("test-token", "1", "   ", 422),
])
def test_invalid_requests_are_http_errors_before_sse(setup_app, token, idol, message, code):
    app, _, fan = setup_app
    with TestClient(app) as client:
        response = send(client, message, token, idol)
    assert response.status_code == code
    assert response.headers["content-type"].startswith("application/json")
    with closing(connect_db(settings.db_path)) as db:
        assert messages.history(db, fan, 1) == []


@pytest.mark.parametrize("mode", ["failure", "partial_failure", "empty"])
def test_failed_stream_has_no_done_and_no_saved_exchange(setup_app, mode):
    app, agent, fan = setup_app
    agent.mode = mode
    with TestClient(app) as client:
        response = send(client)
    assert response.status_code == 200
    assert all(event != "done" for event, _ in parse_events(response))
    with closing(connect_db(settings.db_path)) as db:
        assert messages.history(db, fan, 1) == []


def test_legacy_json_api_still_saves_answer(setup_app):
    app, _, fan = setup_app
    with TestClient(app) as client:
        response = client.post("/idols/1/messages", headers={"Authorization": "Bearer test-token"}, json={"message": "안녕"})
    assert response.status_code == 200
    assert response.json() == {"reply": "기존 답변", "photo_url": None}
    with closing(connect_db(settings.db_path)) as db:
        assert [row["content"] for row in messages.history(db, fan, 1)] == ["안녕", "기존 답변"]


def test_other_fan_finishes_while_photo_is_waiting(setup_app):
    _, _, fan = setup_app

    async def scenario():
        with closing(connect_db(settings.db_path)) as db:
            profile = chat.prepare_stream(db, 1)
        photo, quick = ScriptedAgent("photo"), ScriptedAgent()

        async def consume(user, agent):
            return [event async for event in chat.stream_talk(user, 1, "안녕", agent, profile)]

        waiting = asyncio.create_task(consume(fan, photo))
        try:
            async with asyncio.timeout(3):
                while not photo.started.is_set():
                    await asyncio.sleep(0.01)
                done = await consume(48, quick)
                assert done[-1] == ("done", {"photo_url": None})
                assert not waiting.done()
        finally:
            photo.release.set()
            await waiting

    asyncio.run(scenario())


def test_cancellation_releases_conversation_lock(setup_app):
    _, _, fan = setup_app

    async def scenario():
        with closing(connect_db(settings.db_path)) as db:
            profile = chat.prepare_stream(db, 1)
        photo = ScriptedAgent("photo")

        async def consume(agent):
            return [event async for event in chat.stream_talk(fan, 1, "안녕", agent, profile)]

        waiting = asyncio.create_task(consume(photo))
        async with asyncio.timeout(3):
            while not photo.started.is_set():
                await asyncio.sleep(0.01)
            waiting.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiting
            done = await consume(ScriptedAgent())
        assert done[-1] == ("done", {"photo_url": None})
        with closing(connect_db(settings.db_path)) as db:
            assert len(messages.history(db, fan, 1)) == 2

    asyncio.run(scenario())


def test_save_failure_does_not_send_done(setup_app, monkeypatch):
    app, _, fan = setup_app

    def fail_save(*args):
        raise OSError("database write failed")

    monkeypatch.setattr(messages, "save_exchange", fail_save)
    with TestClient(app) as client:
        response = send(client)
    assert [name for name, _ in parse_events(response)] == ["delta", "delta"]
    with closing(connect_db(settings.db_path)) as db:
        assert messages.history(db, fan, 1) == []


def test_json_waits_for_sse_for_same_conversation(setup_app):
    _, _, fan = setup_app

    async def scenario():
        with closing(connect_db(settings.db_path)) as db:
            profile = chat.prepare_stream(db, 1)
        photo = ScriptedAgent("photo")
        invoked = threading.Event()

        class LegacyAgent(ScriptedAgent):
            def invoke(self, inputs, *, context):
                invoked.set()
                # The preceding SSE exchange must already be visible here.
                assert inputs["messages"][-2]["content"] == "안녕! 반가워!"
                return super().invoke(inputs, context=context)

        async def consume():
            return [event async for event in chat.stream_talk(fan, 1, "사진", photo, profile)]

        def legacy_request():
            with closing(connect_db(settings.db_path)) as db:
                return chat.talk(db, fan, 1, "다음 말", LegacyAgent())

        waiting = asyncio.create_task(consume())
        async with asyncio.timeout(3):
            while not photo.started.is_set():
                await asyncio.sleep(0.01)
            legacy = asyncio.create_task(asyncio.to_thread(legacy_request))
            try:
                await asyncio.sleep(0.05)
                assert not invoked.is_set()
            finally:
                photo.release.set()
            await waiting
            assert (await legacy)["reply"] == "기존 답변"
        with closing(connect_db(settings.db_path)) as db:
            assert [row["content"] for row in messages.history(db, fan, 1)] == [
                "사진", "안녕! 반가워!", "다음 말", "기존 답변"]

    asyncio.run(scenario())


def test_cancelled_waiter_does_not_block_next_request(setup_app):
    _, _, fan = setup_app

    async def scenario():
        with closing(connect_db(settings.db_path)) as db:
            profile = chat.prepare_stream(db, 1)
        photo = ScriptedAgent("photo")

        async def consume(agent):
            return [event async for event in chat.stream_talk(fan, 1, "안녕", agent, profile)]

        active = asyncio.create_task(consume(photo))
        async with asyncio.timeout(3):
            while not photo.started.is_set():
                await asyncio.sleep(0.01)
            waiter = asyncio.create_task(consume(ScriptedAgent()))
            await asyncio.sleep(0.03)
            waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await waiter
            photo.release.set()
            await active
            assert (await consume(ScriptedAgent()))[-1][0] == "done"

    asyncio.run(scenario())


class LocalModel(BaseChatModel):
    """Only the external LLM is replaced; build_agent and tools remain real."""

    @property
    def _llm_type(self):
        return "local-test-model"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        raise AssertionError("The SSE path must consume streaming model output")

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        last = messages[-1]
        if last.type == "human" and "일정" in last.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=[
                {"name": "find_schedule", "args": "{}", "id": "schedule-1", "index": 0}]))
        elif last.type == "human" and "기억" in last.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=[
                {"name": "remember_fan", "args": '{"content":"면접 예정"}', "id": "memo-1", "index": 0}]))
        elif last.type == "human" and "사진" in last.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=[
                {"name": "send_photo", "args": '{"scene":"라디오 부스"}', "id": "photo-1", "index": 0}]))
        else:
            for text in ["안녕! ", "반가워!"]:
                yield ChatGenerationChunk(message=AIMessageChunk(content=text))


@pytest.mark.parametrize("message,notice", [("안녕", None), ("일정 알려줘", "일정을 찾고 있습니다"),
                                             ("내 면접을 기억해 줘", "이야기를 기억하고 있습니다")])
def test_real_langgraph_agent_and_existing_tools(setup_app, monkeypatch, message, notice):
    app, _, fan = setup_app
    monkeypatch.setattr(settings, "upstage_api_key", SecretStr("local-test-placeholder"))
    monkeypatch.setattr(idol_agent, "ChatUpstage", lambda **kwargs: LocalModel())
    # Build the production graph and run its real prompt and tool middleware.
    agent = build_agent()
    app.dependency_overrides[build_agent] = lambda: agent
    with TestClient(app) as client:
        response = send(client, message)
    events = parse_events(response)
    assert events[-1] == ("done", {"photo_url": None})
    assert "".join(data["text"] for name, data in events if name == "delta") == "안녕! 반가워!"
    assert [data["message"] for name, data in events if name == "status"] == ([notice] if notice else [])
    with closing(connect_db(settings.db_path)) as db:
        assert messages.history(db, fan, 1)[-1]["content"] == "안녕! 반가워!"
        if notice == "이야기를 기억하고 있습니다":
            assert db.execute("SELECT content FROM memos WHERE user_number=?", (fan,)).fetchone()[0] == "면접 예정"


def test_live_sse_arrives_before_photo_finishes_and_other_fan_completes(setup_app, monkeypatch):
    app, _, fan = setup_app
    started, release = threading.Event(), threading.Event()

    def simulated_image(profile, scene, destination):
        started.set()
        assert release.wait(timeout=8), "Test must release the simulated photo job"

    monkeypatch.setattr(settings, "upstage_api_key", SecretStr("local-test-placeholder"))
    monkeypatch.setattr(idol_agent, "ChatUpstage", lambda **kwargs: LocalModel())
    monkeypatch.setattr(image_generator, "generate", simulated_image)
    agent = build_agent()
    app.dependency_overrides[build_agent] = lambda: agent
    listener = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    listener.bind(("::1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    worker = threading.Thread(target=lambda: server.run(sockets=[listener]), daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started:
            assert worker.is_alive() and time.monotonic() < deadline
            time.sleep(0.01)

        async def scenario():
            async with httpx.AsyncClient(base_url=f"http://[::1]:{port}", trust_env=False, timeout=5) as client:
                async with client.stream("POST", "/idols/1/messages/stream",
                                         headers={"Authorization": "Bearer test-token"}, json={"message": "사진 부탁해"}) as photo:
                    assert photo.status_code == 200
                    lines = photo.aiter_lines()
                    assert await anext(lines) == "event: status"
                    assert json.loads((await anext(lines))[6:]) == {"message": "사진을 그리고 있습니다"}
                    async with asyncio.timeout(3):
                        while not started.is_set():
                            await asyncio.sleep(0.01)
                    quick = await client.post("/idols/1/messages/stream",
                                              headers={"Authorization": "Bearer other-token"}, json={"message": "안녕"})
                    assert parse_events(quick)[-1] == ("done", {"photo_url": None})
                    assert not release.is_set()
                    release.set()
                    remainder = "\n".join([line async for line in lines])
                    assert "event: done" in remainder
                    assert "/photos/" in remainder

        asyncio.run(scenario())
        with closing(connect_db(settings.db_path)) as db:
            assert len(messages.history(db, fan, 1)) == 2
            assert messages.history(db, fan, 1)[-1]["photo_url"].startswith("/photos/")
    finally:
        release.set()
        server.should_exit = True
        worker.join(timeout=10)
        listener.close()
