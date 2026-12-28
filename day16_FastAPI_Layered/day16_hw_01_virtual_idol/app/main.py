import logging

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import auth, chat, idols, manager, memos, schedules
from app.core.config import settings
from app.db.init_db import initialize_db

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="버추얼 아이돌", dependencies=[Depends(initialize_db, scope="lifespan")])
app.include_router(idols.router)
app.include_router(schedules.router)
app.mount("/profiles", StaticFiles(directory=settings.base_dir / "data" / "profiles"), name="profiles")

app.include_router(auth.router)
app.include_router(memos.router)
app.include_router(manager.router)

(settings.base_dir / "photos").mkdir(exist_ok=True)
app.mount("/photos", StaticFiles(directory=settings.base_dir / "photos"), name="photos")
app.include_router(chat.router)
