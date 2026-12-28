import logging
from contextlib import closing
from datetime import datetime
from zoneinfo import ZoneInfo

from app.agents import image_generator
from app.core.config import settings
from app.db import photos
from app.db.init_db import connect_db

logger = logging.getLogger(__name__)


def create(context, scene):
    day = datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    with closing(connect_db(context.db_path)) as db:
        number = photos.reserve(db, context.user_number, context.idol_number, day)
    if number is None:
        return {"message": "오늘의 사진은 세 장까지입니다. 내일 다시 부탁해 주세요.", "photo_url": None}
    destination = settings.base_dir / "photos" / (number + ".png")
    try:
        image_generator.generate(context.profile, scene, destination)
        url = "/photos/" + destination.name
        with closing(connect_db(context.db_path)) as db:
            photos.finish(db, number, url)
    except (OSError, RuntimeError, TimeoutError):
        logger.warning("Photo generation failed; quota released", exc_info=False)
        destination.unlink(missing_ok=True)
        with closing(connect_db(context.db_path)) as db:
            photos.finish(db, number)
        return {"message": "사진을 만들지 못했습니다. 잠시 후 다시 부탁해 주세요.", "photo_url": None}
    return {"message": "사진을 만들었습니다. 응답의 photo_url로 전달됩니다.", "photo_url": url}
