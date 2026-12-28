import logging
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from openai import APITimeoutError

from app.agents.context import ChatContext
from app.core.config import settings
from app.db import memos, messages
from app.services import idols

logger = logging.getLogger(__name__)
# Keep exchanges for the same fan/idol ordered without keeping any conversation state here.
locks = [threading.Lock() for _ in range(64)]


class UpstreamFailure(RuntimeError):
    pass


def history(db, user_number, idol_number):
    idols.get_idol(db, idol_number)
    return messages.history(db, user_number, idol_number)


def talk(db, user_number, idol_number, message, agent):
    profile = idols.get_idol(db, idol_number)
    with locks[hash((user_number, idol_number)) % len(locks)]:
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
