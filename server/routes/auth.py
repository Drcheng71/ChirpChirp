# routes/auth.py — 微信登录鉴权路由

from datetime import datetime, timezone

import requests
from flask import Blueprint, request, jsonify, g

from config.settings import Config
from config.logger import logger
from middleware.auth import create_token, login_required

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


@auth_bp.route('/login', methods=['POST'])
def login():
    """
    微信登录接口
    前端传入 wx.login() 获取的 code，后端换取 openid 并颁发 JWT

    Request Body:
        { "code": "xxx" }

    Response:
        { "token": "jwt...", "openid": "xxx" }
    """
    data = request.get_json(silent=True) or {}
    code = data.get('code')

    if not code:
        logger.warning('登录请求缺少 code 参数')
        return jsonify({'code': 400, 'message': '缺少 code 参数'}), 400

    logger.info('收到登录请求, code={}...', code[:10])

    # 调用微信 code2Session 接口
    wx_url = Config.WECHAT_CODE2SESSION_URL.format(
        appid=Config.WECHAT_APPID,
        secret=Config.WECHAT_SECRET,
        code=code
    )

    try:
        logger.debug('请求微信 code2Session 接口...')
        resp = requests.get(wx_url, timeout=10)
        wx_data = resp.json()
        logger.debug('微信接口返回: {}', wx_data)
    except Exception as e:
        logger.error('请求微信接口异常: {}', e)
        return jsonify({'code': 500, 'message': '微信接口请求失败'}), 500

    if 'errcode' in wx_data and wx_data['errcode'] != 0:
        logger.error('微信登录失败: errcode={}, errmsg={}',
                     wx_data.get('errcode'), wx_data.get('errmsg'))
        return jsonify({
            'code': 400,
            'message': f"微信登录失败: {wx_data.get('errmsg', '未知错误')}"
        }), 400

    openid = wx_data.get('openid')
    session_key = wx_data.get('session_key')

    if not openid:
        logger.error('微信接口未返回 openid, 返回数据: {}', wx_data)
        return jsonify({'code': 400, 'message': '未获取到 openid'}), 400

    # 从 app.py 注入的 db 实例
    from flask import current_app
    db = current_app.config['db']

    # 查找或创建用户
    now = datetime.now(timezone.utc)
    user = db.users.find_one({'openid': openid})
    if user:
        db.users.update_one(
            {'openid': openid},
            {'$set': {
                'session_key': session_key,
                'last_login_at': now
            }}
        )
        user_id = str(user['_id'])
        logger.info('老用户登录: openid={}..., user_id={}', openid[:8], user_id)
    else:
        result = db.users.insert_one({
            'openid': openid,
            'session_key': session_key,
            'nickname': '',
            'avatar_url': '',
            'created_at': now,
            'last_login_at': now
        })
        user_id = str(result.inserted_id)
        logger.success('新用户注册: openid={}..., user_id={}', openid[:8], user_id)

    # 生成 JWT
    token = create_token(user_id, openid)

    logger.success('用户登录成功: openid={}..., token={}...', openid[:8], token[:20])
    return jsonify({
        'code': 200,
        'token': token,
        'openid': openid
    })

@auth_bp.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    """
    更新用户信息接口
    Request Body:
        { "nickname": "xxx", "avatarUrl": "xxx" }
    """
    data = request.get_json(silent=True) or {}
    nickname = data.get('nickname')
    avatar_url = data.get('avatarUrl')

    if not nickname and not avatar_url:
        return jsonify({'code': 400, 'message': '没有提供任何更新信息'}), 400

    user_id = g.user_id

    from flask import current_app
    from bson.objectid import ObjectId
    db = current_app.config['db']

    update_fields = {}
    if nickname is not None:
        update_fields['nickname'] = nickname
    if avatar_url is not None:
        update_fields['avatar_url'] = avatar_url

    try:
        db.users.update_one(
            {'_id': ObjectId(user_id)},
            {'$set': update_fields}
        )
        logger.success('用户信息更新成功: user_id={}', user_id)
        return jsonify({'code': 200, 'message': '更新成功'})
    except Exception as e:
        logger.error('更新用户信息失败: user_id={}, err={}', user_id, e)
        return jsonify({'code': 500, 'message': '服务器错误'}), 500

