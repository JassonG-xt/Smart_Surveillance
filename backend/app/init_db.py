"""Database initialisation helpers.

中文：数据库初始化辅助函数集合。
"""

from __future__ import annotations

from .databasemodels import Base, DetectionEvent, DetectionRecord, engine
from .utils import get_logger


logger = get_logger(__name__)


def init_database() -> bool:
    """Create database tables defined by SQLAlchemy models.

    中文：根据 SQLAlchemy 模型创建数据库数据表。
    """
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables created successfully")
        return True
    except Exception as exc:
        logger.error("Database initialisation failed: %s", exc)
        return False


if __name__ == "__main__":
    init_database()
