from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra='ignore')
    upstage_api_key: SecretStr | None = None
    base_dir: Path = Path(__file__).resolve().parents[2]

    @property
    def db_path(self) -> Path:
        return self.base_dir / "idol.db"


def find_env():
    for folder in (Path(__file__).resolve().parent, *Path(__file__).resolve().parents):
        candidate = folder / ".env"
        if candidate.is_file():
            return candidate
    return None


settings = Settings(_env_file=find_env(), _env_file_encoding="utf-8")
