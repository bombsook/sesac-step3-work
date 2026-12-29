"""화면에서 사용하는 API 통신과 공통 오류 처리."""

import json as json_module
import os
from collections.abc import Generator
from typing import Any
from urllib.parse import urljoin

import httpx
import streamlit as st

BASE_URL = os.environ.get("IDOL_API_URL", "http://127.0.0.1:8000").rstrip("/")


class APIError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message
        super().__init__(message)


def request(
    method: str,
    path: str,
    *,
    token: str | None = None,
    json: dict | None = None,
    params: dict | None = None,
    timeout: float = 15,
) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = httpx.request(
            method,
            BASE_URL + path,
            headers=headers,
            json=json,
            params=params,
            timeout=httpx.Timeout(timeout, connect=5),
        )
    except httpx.TimeoutException as error:
        raise APIError(
            504,
            "응답을 기다리는 시간이 초과됐어요. 대화 기록을 확인한 뒤 다시 시도해 주세요.",
        ) from error
    except httpx.RequestError as error:
        raise APIError(
            0, "서버에 연결할 수 없어요. API 서버가 켜져 있는지 확인해 주세요."
        ) from error
    if response.is_error:
        messages = {
            401: "아이디와 비밀번호를 확인해 주세요.",
            403: "이 작업을 할 권한이 없어요.",
            404: "요청한 항목을 찾을 수 없어요.",
            409: "이미 등록된 아이디 또는 같은 시각의 일정이 있어요.",
            422: "입력값을 확인해 주세요. 빈 값과 날짜·시간 형식을 확인해 보세요.",
            502: "답변을 만들지 못했어요. 잠시 후 다시 시도해 주세요.",
            504: "응답 시간이 초과됐어요. 대화 기록을 확인한 뒤 다시 시도해 주세요.",
        }
        raise APIError(
            response.status_code,
            messages.get(response.status_code, "요청을 처리하지 못했어요."),
        )
    return None if response.status_code == 204 else response.json()


def media_url(path: str) -> str:
    return urljoin(BASE_URL + "/", path)


def stream_messages(
    idol_number: int, message: str, *, token: str, timeout: float = 600
) -> Generator[tuple[str, dict], None, None]:
    """Read complete SSE frames as they arrive, including keep-alive comments."""
    headers = {"Authorization": f"Bearer {token}", "Accept": "text/event-stream"}
    try:
        with httpx.stream(
            "POST",
            f"{BASE_URL}/idols/{idol_number}/messages/stream",
            headers=headers,
            json={"message": message},
            timeout=httpx.Timeout(timeout, connect=5),
        ) as response:
            if response.is_error:
                errors = {
                    401: "로그인 유효 시간이 지났어요. 다시 로그인해 주세요.",
                    404: "요청한 아이돌을 찾을 수 없어요.",
                    422: "메시지와 아이돌 번호를 확인해 주세요.",
                }
                raise APIError(
                    response.status_code,
                    errors.get(
                        response.status_code,
                        "답변을 시작하지 못했어요. 잠시 후 다시 시도해 주세요.",
                    ),
                )
            if (
                response.headers.get("content-type", "").split(";", 1)[0].strip()
                != "text/event-stream"
            ):
                raise APIError(
                    0, "서버가 실시간 응답을 보내지 않았어요. API 서버를 확인해 주세요."
                )
            event, data = "message", []
            for line in response.iter_lines():
                if line.startswith(":"):
                    continue
                if line:
                    field, _, value = line.partition(":")
                    value = value.removeprefix(" ")
                    if field == "event":
                        event = value
                    elif field == "data":
                        data.append(value)
                    continue
                if data and event in {"status", "delta", "done"}:
                    try:
                        payload = json_module.loads("\n".join(data))
                        key = {
                            "status": "message",
                            "delta": "text",
                            "done": "photo_url",
                        }[event]
                        value = payload[key]
                        if not isinstance(value, str) and not (
                            event == "done" and value is None
                        ):
                            raise ValueError("Invalid event data")
                    except (ValueError, KeyError, TypeError) as error:
                        raise APIError(
                            0, "서버의 실시간 응답 형식이 올바르지 않아요."
                        ) from error
                    yield event, payload
                    if event == "done":
                        return
                event, data = "message", []
    except httpx.TimeoutException as error:
        raise APIError(
            504,
            "응답 대기 시간이 초과됐어요. 대화 기록을 확인한 뒤 다시 시도해 주세요.",
        ) from error
    except httpx.RequestError as error:
        raise APIError(
            0, "서버 연결이 끊겼어요. 대화 기록을 확인한 뒤 다시 시도해 주세요."
        ) from error
    raise APIError(
        0,
        "응답이 완료되기 전에 연결이 끝났어요. 대화 기록을 확인한 뒤 다시 시도해 주세요.",
    )


def reset_session():
    for key in list(st.session_state):
        del st.session_state[key]


def show_error(error: APIError, *, authenticated: bool = True):
    if error.status == 401 and authenticated:
        reset_session()
        st.session_state["notice"] = (
            "로그인 유효 시간이 지났어요. 다시 로그인해 주세요."
        )
        st.rerun()
    st.error(error.message)


def fetch(path: str, **kwargs) -> Any:
    try:
        return request("GET", path, token=st.session_state.get("token"), **kwargs)
    except APIError as error:
        show_error(error)
        st.stop()
