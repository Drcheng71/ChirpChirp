# config/logger.py — Loguru 日志配置

import os
import sys

from loguru import logger

from config.settings import Config

# 移除 loguru 默认 handler（避免重复输出）
logger.remove()

# ========== 日志目录 ==========
LOG_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logs'
)
os.makedirs(LOG_DIR, exist_ok=True)

# ========== 控制台输出 ==========
logger.add(
    sys.stderr,
    level='DEBUG' if Config.DEBUG else 'INFO',
    format=(
        '<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | '
        '<level>{level: <8}</level> | '
        '<cyan>{module}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - '
        '<level>{message}</level>'
    ),
    colorize=True,
)

# ========== 全量日志文件（DEBUG 级别） ==========
logger.add(
    os.path.join(LOG_DIR, 'app_{time:YYYY-MM-DD}.log'),
    level='DEBUG',
    rotation='00:00',     # 每天午夜轮转
    retention='30 days',  # 保留 30 天
    encoding='utf-8',
    format=(
        '{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | '
        '{module}:{function}:{line} - {message}'
    ),
)

# ========== 错误日志文件（WARNING 及以上） ==========
logger.add(
    os.path.join(LOG_DIR, 'error_{time:YYYY-MM-DD}.log'),
    level='WARNING',
    rotation='00:00',
    retention='60 days',
    encoding='utf-8',
    format=(
        '{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | '
        '{module}:{function}:{line} - {message}'
    ),
)
