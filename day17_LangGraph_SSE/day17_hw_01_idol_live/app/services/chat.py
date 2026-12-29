import asyncio
import logging
import threading
from contextlib import aclosing, closing, contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from openai import APITimeoutError
from starlette.concurrency import run_in_threadpool

from app.agents.context import ChatContext
from app.core.config import settings
from app.db import memos, messages
from app.db.init_db import connect_db
from app.services import idols

logger = logging.getLogger(__name__)
# Share ordering between JSON and SSE requests without blocking unrelated fans.
locks = {}
locks_guard = threading.Lock()


@contextmanager
def conversation_lock(user_number, idol_number):
    key = (user_number, idol_number)
    with locks_guard:
        lock, count = locks.get(key, (threading.Lock(), 0))
        locks[key] = (lock, count + 1)
    try:
        yield lock
    finally:
        with locks_guard:
            _, count = locks[key]
            if count == 1:
                del locks[key]
            else:
                locks[key] = (lock, count - 1)


class UpstreamFailure(RuntimeError):
    pass


def history(db, user_number, idol_number):
    idols.get_idol(db, idol_number)
    return messages.history(db, user_number, idol_number)


def talk(db, user_number, idol_number, message, agent):
    profile = idols.get_idol(db, idol_number)
    with conversation_lock(user_number, idol_number) as lock, lock:
        context = ChatContext(user_number, idol_number, settings.db_path, profile,
                              memos.list_owned(db, user_number, idol_number),
                              datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds"))
        recent = messages.history(db, user_number, idol_number, 10)
        inputs = [{"role": item["role"], "content": item["content"]} for item in recent]
        inputs.append({"role": "user", "content": message})
        try:
            result = agent.invoke({"messages": inputs}, context=context)
            answer = result["messages"][-1]
            reply = answer.text if hasattr(answer, "text") else answer.content
            if not isinstance(reply, str) or not reply.strip():
                raise UpstreamFailure("모델이 답변을 반환하지 않았습니다")
        except (TimeoutError, httpx.TimeoutException, APITimeoutError) as error:
            raise TimeoutError("응답 시간이 초과되었습니다") from error
        except Exception as error:
            logger.warning("Chat failed (%s); user=%s idol=%s", type(error).__name__, user_number, idol_number)
            raise UpstreamFailure("답변을 만들지 못했습니다. 잠시 후 다시 시도해 주세요") from error
        messages.save_exchange(db, user_number, idol_number, message, reply, context.photo_url)
        return {"reply": reply, "photo_url": context.photo_url}


def prepare_stream(db, idol_number):
    """Run from an API dependency, before SSE response headers are sent."""
    return idols.get_idol(db, idol_number)


def _stream_inputs(user_number, idol_number, message, profile):
    # These short-lived connections never span a model or photo wait.
    with closing(connect_db(settings.db_path)) as db:
        context = ChatContext(user_number, idol_number, settings.db_path, profile,
                              memos.list_owned(db, user_number, idol_number),
                              datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="seconds"))
        recent = messages.history(db, user_number, idol_number, 10)
    inputs = [{"role": item["role"], "content": item["content"]} for item in recent]
    inputs.append({"role": "user", "content": message})
    return context, inputs


def _save_stream(context, message, reply):
    with closing(connect_db(context.db_path)) as db:
        messages.save_exchange(db, context.user_number, context.idol_number,
                               message, reply, context.photo_url)


async def stream_talk(user_number, idol_number, message, agent, profile):
    notices = {"find_schedule": "일정을 찾고 있습니다",
               "send_photo": "사진을 그리고 있습니다",
               "remember_fan": "이야기를 기억하고 있습니다"}
    try:
        with conversation_lock(user_number, idol_number) as lock:
            # A blocking acquire (including in a cancelled worker) could stall
            # other fans or leave a lock acquired after the request has gone.
            while not lock.acquire(blocking=False):
                await asyncio.sleep(0.01)
            try:
                context, inputs = await run_in_threadpool(
                    _stream_inputs, user_number, idol_number, message, profile)
                parts = []
                completed = False
                async with aclosing(agent.astream_events(
                    {"messages": inputs}, context=context, version="v2"
                )) as events:
                    async for event in events:
                        kind = event["event"]
                        if kind == "on_tool_start" and event["name"] in notices:
                            yield "status", {"message": notices[event["name"]]}
                        elif kind == "on_chat_model_stream" and event.get("metadata", {}).get("langgraph_node") == "model":
                            text = event["data"]["chunk"].text
                            if text:
                                parts.append(text)
                                yield "delta", {"text": text}
                        elif kind == "on_chain_end" and not event.get("parent_ids"):
                            output = event["data"]["output"]["messages"]
                            completed = bool(output and output[-1].type == "ai"
                                             and output[-1].text.strip()
                                             and not output[-1].tool_calls)
                reply = "".join(parts)
                if not completed or not reply.strip():
                    raise UpstreamFailure("모델이 답변을 반환하지 않았습니다")
                await run_in_threadpool(_save_stream, context, message, reply)
            finally:
                lock.release()
        yield "done", {"photo_url": context.photo_url}
    except Exception as error:
        # HTTP headers are already sent; an incomplete stream has no done event.
        logger.warning("Stream failed (%s); user=%s idol=%s",
                       type(error).__name__, user_number, idol_number)
