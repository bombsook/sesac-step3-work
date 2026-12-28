"""화면에서 사용하는 API 통신과 공통 오류 처리."""

import os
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
