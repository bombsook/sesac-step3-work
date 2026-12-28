from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_upstage import ChatUpstage

from app.agents.context import ChatContext
from app.agents.prompts import idol_prompt
from app.agents.tools import find_schedule, remember_fan, send_photo
from app.core.config import settings


def build_agent():
    if settings.upstage_api_key is None:
        raise RuntimeError("UPSTAGE_API_KEY 설정이 필요합니다")
    model = ChatUpstage(model="solar-mini-4-5", api_key=settings.upstage_api_key.get_secret_value(),
                        base_url="https://api.upstage.ai/v1", timeout=60, max_retries=0, temperature=0)
    return create_agent(model=model, tools=[find_schedule, remember_fan, send_photo],
                        middleware=[idol_prompt, ModelCallLimitMiddleware(run_limit=5, exit_behavior="error")],
                        context_schema=ChatContext)
