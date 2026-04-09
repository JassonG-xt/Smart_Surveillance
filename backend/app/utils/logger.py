"""Centralised Loguru logger configuration.

中文：集中管理 Loguru 日志配置的模块。
"""

from __future__ import annotations

import os
import sys
from typing import Optional

from loguru import logger

from .config import get_config


def setup_logger(
    log_level: Optional[str] = None,
    log_file: Optional[str] = None,
    rotation: str = "1 day",
    retention: str = "30 days",
) -> None:
    """Configure Loguru sinks according to application settings.

    中文：根据应用配置初始化 Loguru 输出通道。
    """
    config = get_config()
    logger.remove()

    level = log_level or config.LOG_LEVEL

    logger.add(
        sys.stdout,
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>",
        colorize=True,
    )

    target_file = log_file
    if not target_file:
        log_dir = os.path.join(config.DATA_DIR, "logs")
        os.makedirs(log_dir, exist_ok=True)
        target_file = os.path.join(log_dir, "app.log")

    logger.add(
        target_file,
        level=level,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        rotation=rotation,
        retention=retention,
        encoding="utf-8",
    )


def get_logger(name: Optional[str] = None):
    """Return a logger optionally bound to a module name.

    中文：按需绑定模块名称并返回日志记录器。
    """
    return logger.bind(name=name) if name else logger


setup_logger()
