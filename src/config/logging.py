"""
日志配置模块

统一的日志配置，支持文件输出和控制台输出。
"""

import logging
import sys
from pathlib import Path
from loguru import logger
from typing import Optional

from .settings import settings


class InterceptHandler(logging.Handler):
    """将标准库logging重定向到loguru"""

    def emit(self, record):
        # 获取对应的loguru级别
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # 找到调用者的栈帧
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging():
    """设置应用日志配置"""

    # 移除默认处理器
    logger.remove()

    # 日志格式
    log_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )

    # 控制台输出
    logger.add(
        sys.stderr,
        format=log_format,
        level=settings.log_level,
        colorize=True,
        backtrace=True,
        diagnose=True,
    )

    # 确保日志目录存在
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    # 应用日志文件
    logger.add(
        log_dir / "app.log",
        format=log_format,
        level=settings.log_level,
        rotation="1 day",
        retention="30 days",
        compression="gz",
        backtrace=True,
        diagnose=True,
    )

    # API访问日志
    logger.add(
        log_dir / "api.log",
        format=log_format,
        level="INFO",
        rotation="1 day",
        retention="30 days",
        compression="gz",
        filter=lambda record: "api" in record["extra"],
    )

    # 任务执行日志
    logger.add(
        log_dir / "worker.log",
        format=log_format,
        level="INFO",
        rotation="1 day",
        retention="30 days",
        compression="gz",
        filter=lambda record: "worker" in record["extra"],
    )

    # 错误日志
    logger.add(
        log_dir / "error.log",
        format=log_format,
        level="ERROR",
        rotation="1 day",
        retention="90 days",
        compression="gz",
    )

    # 拦截标准库日志
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    # 设置第三方库日志级别
    logging.getLogger("uvicorn").handlers = []
    logging.getLogger("uvicorn.access").handlers = []
    logging.getLogger("fastapi").handlers = []
    logging.getLogger("celery").handlers = []

    return logger


def get_logger(name: Optional[str] = None) -> "logger":
    """获取logger实例"""
    if name:
        return logger.bind(name=name)
    return logger


# 预配置的专用logger
api_logger = logger.bind(api=True)
worker_logger = logger.bind(worker=True)
monitor_logger = logger.bind(monitor=True)