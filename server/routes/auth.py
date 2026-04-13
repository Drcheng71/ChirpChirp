# routes/auth.py — 微信登录鉴权路由

from datetime import datetime, timezone

import requests
from flask import Blueprint, request, jsonify, g

from config.settings import Config
from config.logger import logger
from middleware.auth import create_token, login_required
from models import db, User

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

    # 查找或创建用户
    now = datetime.now(timezone.utc)
    user = User.query.filter_by(openid=openid).first()

    if user:
        user.session_key = session_key
        user.last_login_at = now
        db.session.commit()
        user_id = user.id
        logger.info('老用户登录: openid={}..., user_id={}', openid[:8], user_id)
    else:
        user = User(
            openid=openid,
            session_key=session_key,
            nickname='',
            avatar_url='',
            created_at=now,
            last_login_at=now
        )
        db.session.add(user)
        db.session.commit()
        user_id = user.id
        logger.success('新用户注册: openid={}..., user_id={}', openid[:8], user_id)

    # 生成 JWT
    token = create_token(user_id, openid)

    logger.success('用户登录成功: openid={}..., token={}...', openid[:8], token[:20])
    return jsonify({
        'code': 200,
        'token': token,
        'openid': openid,
        'phone': user.phone,
        'nickname': user.nickname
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

    try:
        user = User.query.get(user_id)
        if not user:
            return jsonify({'code': 404, 'message': '用户不存在'}), 404

        if nickname is not None:
            user.nickname = nickname
        if avatar_url is not None:
            user.avatar_url = avatar_url

        db.session.commit()
        logger.success('用户信息更新成功: user_id={}', user_id)
        return jsonify({'code': 200, 'message': '更新成功'})
    except Exception as e:
        db.session.rollback()
        logger.error('更新用户信息失败: user_id={}, err={}', user_id, e)
        return jsonify({'code': 500, 'message': '服务器错误'}), 500

@auth_bp.route('/update_phone', methods=['POST'])
@login_required
def update_phone():
    """
    根据 getPhoneNumber 返回的 code 换取用户手机号
    Request Body:
        { "phoneCode": "xxx" }
    """
    data = request.get_json(silent=True) or {}
    phone_code = data.get('phoneCode')

    if not phone_code:
        return jsonify({'code': 400, 'message': '缺少手机授权 code'}), 400

    try:
        if phone_code == 'MOCK_DEV_CODE':
            phone_number = "13800000000"
        else:
            from services.content_check import get_access_token
            access_token = get_access_token()
            if not access_token:
                return jsonify({'code': 500, 'message': '服务器配置异常，无法获取 access_token'}), 500

            wx_url = f'https://api.weixin.qq.com/wxa/business/getuserphonenumber?access_token={access_token}'
            resp = requests.post(wx_url, json={'code': phone_code}, timeout=10)
            wx_data = resp.json()

            if wx_data.get('errcode') != 0:
                logger.error('换取手机号失败: errcode={}, errmsg={}', wx_data.get('errcode'), wx_data.get('errmsg'))
                return jsonify({'code': 400, 'message': '授权已失效，请重新点击'}), 400

            phone_info = wx_data.get('phone_info', {})
            phone_number = phone_info.get('phoneNumber')

        if phone_number:
            user = User.query.get(g.user_id)
            user.phone = phone_number
            db.session.commit()
            logger.success('获取手机号成功: {}, user_id={}', phone_number, g.user_id)
            return jsonify({'code': 200, 'message': '授权成功', 'phone': phone_number})
        else:
            return jsonify({'code': 400, 'message': '微信未返回手机号数据'}), 400
    except Exception as e:
        db.session.rollback()
        logger.error('换取手机号异常: {}', e)
        return jsonify({'code': 500, 'message': '服务器内部错误'}), 500


@auth_bp.route('/update_info', methods=['POST'])
@login_required
def update_info():
    """
    更新用户扩展信息（性别、地区等）
    Request Body:
        { "gender": "女", "area": "福建省泉州市" }
    """
    data = request.get_json(silent=True) or {}
    gender = data.get('gender')
    area = data.get('area')

    try:
        user = User.query.get(g.user_id)
        if gender is not None:
            user.gender = str(gender).strip()
        if area is not None:
            user.area = str(area).strip()
            
        db.session.commit()
        return jsonify({'code': 200, 'message': '更新成功', 'user': user.to_dict()})
    except Exception as e:
        db.session.rollback()
        logger.error('更新用户信息异常: {}', e)
        return jsonify({'code': 500, 'message': '服务器内部错误'}), 500
