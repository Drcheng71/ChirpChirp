# config/settings.py — 全局配置

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """应用配置"""

    # ========== 微信小程序配置 ==========
    WECHAT_APPID = os.getenv('WECHAT_APPID', 'YOUR_APPID')
    WECHAT_SECRET = os.getenv('WECHAT_SECRET', 'YOUR_APPSECRET')

    # 微信 code2Session 接口
    WECHAT_CODE2SESSION_URL = (
        'https://api.weixin.qq.com/sns/jscode2session'
        '?appid={appid}&secret={secret}&js_code={code}'
        '&grant_type=authorization_code'
    )

    # ========== JWT 配置 ==========
    JWT_SECRET = os.getenv('JWT_SECRET', 'your-jwt-secret-change-in-production')
    JWT_EXPIRES_HOURS = int(os.getenv('JWT_EXPIRES_HOURS', '72'))

    # ========== MySQL 配置 ==========
    MYSQL_URI = os.getenv('MYSQL_URI', 'mysql+pymysql://root:123456@localhost:3306/audio_collector?charset=utf8mb4')

    # ========== MongoDB 配置（仅迁移使用） ==========
    MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb://localhost:27017')
    MONGODB_DB = os.getenv('MONGODB_DB', 'audio_collector')

    # ========== 文件上传配置 ==========
    UPLOAD_DIR = os.getenv(
        'UPLOAD_DIR',
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'uploads')
    )
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 最大 50MB
    ALLOWED_EXTENSIONS = {'mp3', 'aac', 'wav', 'silk', 'amr', 'm4a'}

    # ========== 服务器配置 ==========
    HOST = os.getenv('HOST', '0.0.0.0')
    PORT = int(os.getenv('PORT', '5000'))
    DEBUG = os.getenv('DEBUG', 'True').lower() in ('true', '1', 'yes')

    # ========== 管理后台配置 ==========
    ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
    ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'jijizhacha2026')
    ADMIN_SECRET = os.getenv('ADMIN_SECRET', 'admin-jwt-secret-change-in-prod')
