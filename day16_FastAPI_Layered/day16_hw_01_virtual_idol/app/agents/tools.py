import logging
from contextlib import closing

from langchain.tools import ToolRuntime, tool

from app.agents.context import ChatContext
from app.db.init_db import connect_db
from app.services import photos

logger = logging.getLogger(__name__)


def record(context, name):
    context.tool_calls.append(name)
    logger.info("tool=%s user=%s idol=%s", name, context.user_number, context.idol_number)


@tool
def find_schedule(runtime: ToolRuntime[ChatContext]) -> list[dict]:
    """일정 질문에 답하기 전에 먼저 호출합니다. 이 아이돌의 현재 이후 일정을 시간순으로 찾습니다."""
    from app.db.schedules import upcoming
    context = runtime.context
    record(context, "find_schedule")
    with closing(connect_db(context.db_path)) as db:
        return upcoming(db, context.idol_number, context.now)


@tool
def remember_fan(content: str, runtime: ToolRuntime[ChatContext]) -> str:
    """팬이 근황이나 취향을 말하면 답하기 전에 먼저 호출합니다. 이 팬과 아이돌에게만 메모를 저장합니다."""
    from app.db.memos import save
    context = runtime.context
    record(context, "remember_fan")
    if not content.strip():
        return "빈 메모는 저장하지 않았습니다."
    with closing(connect_db(context.db_path)) as db:
        save(db, context.user_number, context.idol_number, content.strip())
    return "메모를 저장했습니다."


@tool
def send_photo(scene: str, runtime: ToolRuntime[ChatContext]) -> str:
    """팬이 사진을 부탁하면 호출합니다. 허용된 장면만 짧게 묘사합니다. 성적 노출이나 성행위는 거절합니다."""
    context = runtime.context
    record(context, "send_photo")
    if context.photo_attempted:
        return "이 대화에서는 이미 사진 생성을 시도했습니다. 다시 생성하지 않습니다."
    context.photo_attempted = True
    result = photos.create(context, scene)
    context.photo_url = result.get("photo_url")
    return result["message"]
