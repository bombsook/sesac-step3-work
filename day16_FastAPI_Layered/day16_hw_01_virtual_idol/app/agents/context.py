from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ChatContext:
    user_number: int
    idol_number: int
    db_path: Path
    profile: dict
    memos: list
    now: str
    photo_url: str | None = None
    photo_attempted: bool = False
    tool_calls: list[str] = field(default_factory=list)
