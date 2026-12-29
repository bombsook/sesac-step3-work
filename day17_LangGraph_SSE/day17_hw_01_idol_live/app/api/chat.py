from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, field_validator

from app.agents.idol_agent import build_agent
from app.core.dependencies import CurrentUser, Database
from app.services import chat

router = APIRouter(prefix="/idols", tags=["대화"])
Agent = Annotated[object, Depends(build_agent, scope="lifespan")]


class ChatRequest(BaseModel):
    message: str

    @field_validator("message")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("메시지가 비어 있습니다")
        return value


class ChatResponse(BaseModel):
    reply: str
    photo_url: str | None


class Message(BaseModel):
    role: str
    content: str
    photo_url: str | None


@router.post("/{idol_number}/messages", response_model=ChatResponse,
             responses={401: {"description": "로그인 필요"}, 404: {"description": "아이돌 없음"},
                        502: {"description": "외부 모델 응답 실패"}, 504: {"description": "외부 모델 시간 초과"}})
def talk(idol_number: Annotated[int, Path(gt=0)], data: ChatRequest, db: Database, user: CurrentUser, agent: Agent):
    try:
        return chat.talk(db, user["user_number"], idol_number, data.message, agent)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except TimeoutError as error:
        raise HTTPException(504, str(error)) from error
    except chat.UpstreamFailure as error:
        raise HTTPException(502, str(error)) from error


@router.get("/{idol_number}/messages", response_model=list[Message],
            responses={401: {"description": "로그인 필요"}, 404: {"description": "아이돌 없음"}})
def history(idol_number: Annotated[int, Path(gt=0)], db: Database, user: CurrentUser):
    try:
        return chat.history(db, user["user_number"], idol_number)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


def stream_profile(idol_number: Annotated[int, Path(gt=0)], db: Database):
    try:
        return chat.prepare_stream(db, idol_number)
    except LookupError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/{idol_number}/messages/stream", response_class=EventSourceResponse,
             responses={401: {"description": "로그인 필요"},
                        404: {"description": "아이돌 없음"}})
async def talk_stream(idol_number: Annotated[int, Path(gt=0)], data: ChatRequest,
                      user: CurrentUser, agent: Agent,
                      profile: Annotated[dict, Depends(stream_profile)]) -> AsyncIterator[ServerSentEvent]:
    async with aclosing(chat.stream_talk(
        user["user_number"], idol_number, data.message, agent, profile
    )) as events:
        async for name, payload in events:
            yield ServerSentEvent(event=name, data=payload)
