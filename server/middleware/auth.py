# middleware/auth.py — JWT 鉴权中间件

import functools
from datetime import datetime, timedelta, timezone

import jwt
from flask import request, jsonify, g

from config.settings import Config
from config.logger import logger


def create_token(user_id: int, openid: str) -> str:
    """
    生成 JWT Token
    :param user_id: MySQL 用户 ID (整数)
    :param openid: 微信 openid
    :return: JWT 字符串
    """
    payload = {
        'user_id': user_id,
        'openid': openid,
        'exp': datetime.now(timezone.utc) + timedelta(hours=Config.JWT_EXPIRES_HOURS),
        'iat': datetime.now(timezone.utc)
    }
    token = jwt.encode(payload, Config.JWT_SECRET, algorithm='HS256')
    logger.debug('JWT 生成成功: user_id={}, openid={}..., 有效期={}h',
                 user_id, openid[:8], Config.JWT_EXPIRES_HOURS)
    return token


def verify_token(token: str) -> dict:
    """
    验证 JWT Token
    :return: payload dict 或 None
    """
    try:
        payload = jwt.decode(token, Config.JWT_SECRET, algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning('JWT Token 已过期')
        return None
    except jwt.InvalidTokenError as e:
        logger.warning('JWT Token 无效: {}', e)
        return None


def login_required(f):
    """
    装饰器：要求请求携带有效的 JWT Token
    验证通过后将 user_id 和 openid 存入 flask.g
    """
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            logger.warning('请求缺少 Bearer Token: {} {}', request.method, request.path)
            return jsonify({'code': 401, 'message': '缺少认证 Token'}), 401

        token = auth_header[7:]
        payload = verify_token(token)
        if not payload:
            logger.warning('Token 验证失败: {} {}', request.method, request.path)
            return jsonify({'code': 401, 'message': 'Token 无效或已过期'}), 401

        user_id = payload.get('user_id')
        if isinstance(user_id, str) and not user_id.isdigit():
            logger.warning('检测到旧版 MongoDB Token，要求重新登录: {}', user_id)
            return jsonify({'code': 401, 'message': '登录状态已过期 (旧版Token)，请重新登录'}), 401

        g.user_id = int(user_id)
        g.openid = payload.get('openid')
        logger.debug('鉴权通过: user_id={}, openid={}...', g.user_id, g.openid[:8])
        return f(*args, **kwargs)

    return decorated
