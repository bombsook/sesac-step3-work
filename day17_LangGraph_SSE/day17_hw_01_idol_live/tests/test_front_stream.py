import importlib
import json
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def api_client(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "front"))
    return importlib.import_module("api_client")


def wire(events):
    return "".join(
        f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        for name, data in events
    )


def test_sse_client_decodes_events_incrementally_and_closes(api_client, monkeypatch):
    consumed = []

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            for i, frame in enumerate(
                [
                    ': ping\r\n\r\nevent: status\r\ndata: {"message":"사진을 그리고 있습니다"}\r\n\r\n',
                    'event: delta\ndata: {"text":"안녕! "}\n\n',
                    'event: done\ndata: {"photo_url":"/photos/test.png"}\n\n',
                ]
            ):
                consumed.append(i)
                raw = frame.encode("utf-8")
                yield raw[:45]
                yield raw[45:]

        def close(self):
            consumed.append("closed")

    def handler(request):
        assert request.url.path == "/idols/4/messages/stream"
        assert request.headers["Authorization"] == "Bearer test-token"
        assert request.headers["Accept"] == "text/event-stream"
        assert json.loads(request.content) == {"message": "사진 부탁해"}
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream; charset=utf-8"},
            stream=Stream(),
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(api_client.httpx, "stream", client.stream)
        events = api_client.stream_messages(4, "사진 부탁해", token="test-token")
        assert next(events) == ("status", {"message": "사진을 그리고 있습니다"})
        assert consumed == [0]  # Do not wait for the complete answer first.
        assert list(events) == [
            ("delta", {"text": "안녕! "}),
            ("done", {"photo_url": "/photos/test.png"}),
        ]
        assert consumed[-1] == "closed"


@pytest.mark.parametrize("code", [401, 404, 422])
def test_sse_client_preserves_preflight_error_status(api_client, monkeypatch, code):
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(code, json={"detail": "error"})
        )
    ) as client:
        monkeypatch.setattr(api_client.httpx, "stream", client.stream)
        with pytest.raises(api_client.APIError) as caught:
            list(api_client.stream_messages(4, "안녕", token="test-token"))
    assert caught.value.status == code


@pytest.mark.parametrize(
    "body",
    [
        wire([("delta", {"text": "일부만"})]),
        "event: delta\ndata: invalid-json\n\n",
        wire([("done", {})]),
        wire([("delta", {"text": 123})]),
    ],
)
def test_incomplete_or_invalid_stream_is_not_success(api_client, monkeypatch, body):
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, headers={"content-type": "text/event-stream"}, text=body
            )
        )
    ) as client:
        monkeypatch.setattr(api_client.httpx, "stream", client.stream)
        with pytest.raises(api_client.APIError):
            list(api_client.stream_messages(4, "안녕", token="test-token"))


@pytest.mark.parametrize(
    "photo_url,interrupted", [(None, False), ("/photos/test.png", False), (None, True)]
)
def test_fan_page_renders_sse_answer_and_completion(
    api_client, monkeypatch, photo_url, interrupted
):
    profile = {
        "idol_number": 4,
        "name": "테스트 아이돌",
        "image_url": "/profiles/test.png",
        "catchphrase": "반가워",
        "world": "방송국",
        "personality": "다정함",
        "likes": ["라디오"],
    }
    history = []

    def handler(request):
        path = request.url.path
        if request.method == "GET":
            data = {
                "/auth/me": {"nickname": "테스트팬", "role": "fan"},
                "/idols": [profile],
                "/idols/4": profile,
                "/idols/4/messages": history,
            }.get(path)
            return httpx.Response(200, json=data)
        if path != "/idols/4/messages/stream":
            return httpx.Response(404, json={"detail": "Use the SSE endpoint"})
        events = [
            ("status", {"message": "사진을 그리고 있습니다"}),
            ("delta", {"text": "안녕! "}),
            ("delta", {"text": "반가워!"}),
        ]
        if not interrupted:
            events.append(("done", {"photo_url": photo_url}))
            history.extend(
                [
                    {"role": "user", "content": "사진 부탁해", "photo_url": None},
                    {
                        "role": "assistant",
                        "content": "안녕! 반가워!",
                        "photo_url": photo_url,
                    },
                ]
            )
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, text=wire(events)
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(api_client.httpx, "request", client.request)
        monkeypatch.setattr(api_client.httpx, "stream", client.stream)
        app = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "front" / "app.py"),
            default_timeout=10,
        )
        app.session_state["token"] = "test-token"
        app.run()
        assert not app.exception
        app.chat_input[0].set_value("사진 부탁해").run()
        assert not app.exception
        assert any(item.value == "안녕! 반가워!" for item in app.markdown)
        if interrupted:
            assert app.error
            assert app.status[0].state == "error"
        else:
            assert not app.error
            assert app.status[0].state == "complete"
            assert len(app.image) == (2 if photo_url else 1)
            app.run()  # Replay DB history without sending the message twice.
            assert not app.exception
            assert [item.value for item in app.markdown].count("안녕! 반가워!") == 1
