# routes/admin.py — 管理后台路由（登录 + 审核 + 用户管理）

import os
import functools
import tempfile
from datetime import datetime, timezone, timedelta

import jwt
from flask import Blueprint, request, jsonify, current_app, render_template, g
from bson import ObjectId

from config.settings import Config
from config.logger import logger

admin_bp = Blueprint('admin', __name__, url_prefix='/api/admin')


# ====== 管理员鉴权 ======

def _create_admin_token(username):
    """生成管理员 JWT"""
    payload = {
        'admin': True,
        'username': username,
        'exp': datetime.now(timezone.utc) + timedelta(hours=24),
        'iat': datetime.now(timezone.utc)
    }
    return jwt.encode(payload, Config.ADMIN_SECRET, algorithm='HS256')


def _verify_admin_token(token):
    """验证管理员 JWT"""
    try:
        payload = jwt.decode(token, Config.ADMIN_SECRET, algorithms=['HS256'])
        if payload.get('admin'):
            return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        pass
    return None


def admin_required(f):
    """管理员鉴权装饰器"""
    @functools.wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return jsonify({'code': 401, 'message': '未登录'}), 401
        token = auth_header[7:]
        payload = _verify_admin_token(token)
        if not payload:
            return jsonify({'code': 401, 'message': '登录已过期，请重新登录'}), 401
        g.admin_user = payload.get('username')
        return f(*args, **kwargs)
    return decorated


# ====== 登录 & 页面 ======



@admin_bp.route('/login', methods=['POST'])
def admin_login():
    """
    管理员登录

    Request Body:
        { "username": "admin", "password": "xxx" }
    """
    data = request.get_json(silent=True) or {}
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if username == Config.ADMIN_USERNAME and password == Config.ADMIN_PASSWORD:
        token = _create_admin_token(username)
        logger.success('管理员登录成功: {}', username)
        return jsonify({'code': 200, 'token': token, 'username': username})
    else:
        logger.warning('管理员登录失败: username={}', username)
        return jsonify({'code': 401, 'message': '用户名或密码错误'}), 401


@admin_bp.route('/check_auth', methods=['GET'])
@admin_required
def check_auth():
    """检查管理员登录状态"""
    return jsonify({'code': 200, 'username': g.admin_user})


# ====== 团队管理 ======

@admin_bp.route('/create_team', methods=['POST'])
@admin_required
def create_team():
    """
    创建新团队

    Request Body:
        { "team_name": "xx团队", "invite_code": "ABC123", "region": "福建龙岩", "dialect": "客家话", "packet_size": 10 }
    """
    data = request.get_json(silent=True) or {}
    team_name = data.get('team_name', '').strip()
    invite_code = data.get('invite_code', '').strip().upper()
    region = data.get('region', '').strip()
    dialect = data.get('dialect', '').strip()
    packet_size = int(data.get('packet_size', 10))

    if not team_name or not invite_code:
        return jsonify({'code': 400, 'message': '团队名称和邀请码不能为空'}), 400

    db = current_app.config['db']

    if db.teams.find_one({'invite_code': invite_code}):
        return jsonify({'code': 400, 'message': '邀请码已存在，请换一个'}), 400

    now = datetime.now(timezone.utc)
    doc = {
        'team_name': team_name,
        'invite_code': invite_code,
        'region': region,
        'dialect': dialect,
        'packet_size': packet_size,
        'created_at': now,
        'updated_at': now
    }
    result = db.teams.insert_one(doc)

    logger.success('创建团队: name={}, code={}, id={}', team_name, invite_code, str(result.inserted_id))
    return jsonify({
        'code': 200,
        'message': '创建成功',
        'team_id': str(result.inserted_id),
        'invite_code': invite_code
    })


@admin_bp.route('/teams', methods=['GET'])
@admin_required
def list_teams():
    """获取所有团队列表"""
    db = current_app.config['db']
    teams = list(db.teams.find().sort('created_at', -1))

    result = []
    for t in teams:
        packet_count = db.packets.count_documents({'team_id': t['_id']})
        audio_count = db.audio_records.count_documents({'team_id': t['_id']})
        member_count = len(db.packets.distinct('user_id', {'team_id': t['_id']}))
        
        # Task statistics calculation
        total_tasks = len(db.text_tasks.distinct('package_id', {'team_id': t['_id']}))
        claimed_tasks = len(db.packets.distinct('package_id', {'team_id': t['_id'], 'package_id': {'$ne': None}}))
        unclaimed_tasks = max(0, total_tasks - claimed_tasks)
        
        recording_tasks = db.packets.count_documents({'team_id': t['_id'], 'status': 'recording'})
        submitted_tasks = db.packets.count_documents({'team_id': t['_id'], 'status': 'submitted'})
        approved_tasks = db.packets.count_documents({'team_id': t['_id'], 'status': 'approved'})

        result.append({
            '_id': str(t['_id']),
            'team_name': t.get('team_name', ''),
            'invite_code': t.get('invite_code', ''),
            'region': t.get('region', ''),
            'dialect': t.get('dialect', ''),
            'packet_size': t.get('packet_size', 10),
            'packet_count': packet_count,
            'audio_count': audio_count,
            'member_count': member_count,
            'total_tasks': total_tasks,
            'unclaimed_tasks': unclaimed_tasks,
            'recording_tasks': recording_tasks,
            'submitted_tasks': submitted_tasks,
            'approved_tasks': approved_tasks,
            'created_at': t.get('created_at', '').isoformat() if t.get('created_at') else ''
        })

    return jsonify({'code': 200, 'list': result, 'total': len(result)})


@admin_bp.route('/delete_team', methods=['DELETE'])
@admin_required
def delete_team():
    """删除团队"""
    team_id = request.args.get('team_id', '')
    if not team_id:
        return jsonify({'code': 400, 'message': '缺少 team_id'}), 400

    db = current_app.config['db']
    try:
        obj_id = ObjectId(team_id)
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    db.teams.delete_one({'_id': obj_id})
    logger.info('删除团队: team_id={}', team_id)
    return jsonify({'code': 200, 'message': '删除成功'})


# ====== 用户管理 ======

@admin_bp.route('/team_members', methods=['GET'])
@admin_required
def team_members():
    """
    获取指定团队的用户列表

    Query Params:
        team_id: 团队 ID (可选)
    """
    team_id = request.args.get('team_id', '')
    db = current_app.config['db']
    
    query = {}
    team_oid = None
    if team_id:
        try:
            team_oid = ObjectId(team_id)
            query['team_id'] = team_oid
        except Exception:
            return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    # 获取参与者的 user_id
    user_ids = db.packets.distinct('user_id', query)

    # Bulk fetch users
    valid_user_oids = []
    for uid in user_ids:
        try: valid_user_oids.append(ObjectId(uid))
        except: pass
    users_dict = {str(u['_id']): u for u in db.users.find({'_id': {'$in': valid_user_oids}})} if valid_user_oids else {}

    members = []
    for uid in user_ids:
        user = users_dict.get(str(uid))
        
        # 统计该用户在当前查询上下文(单团队或全部团队)的包数和音频数
        user_query = {'user_id': uid}
        if team_oid:
            user_query['team_id'] = team_oid

        pkt_count = db.packets.count_documents(user_query)
        audio_count = db.audio_records.count_documents(user_query)

        # 检查是否被拉黑
        is_blacklisted = False
        team_name_str = "全部相关团队"
        if team_oid:
            is_blacklisted = db.blacklist.find_one({'team_id': team_oid, 'user_id': uid}) is not None
            team = db.teams.find_one({'_id': team_oid})
            if team:
                team_name_str = team.get('team_name', '')

        members.append({
            'user_id': uid,
            'team_id': str(team_oid) if team_oid else '',
            'team_name': team_name_str,
            'openid': user.get('openid', '')[:12] + '...' if user and user.get('openid') else '-',
            'nickname': user.get('nickname', '') if user else '',
            'avatar_url': user.get('avatar_url', '') if user else '',
            'packets_claimed': pkt_count,
            'audio_submitted': audio_count,
            'is_blacklisted': is_blacklisted,
            'joined_at': user.get('created_at', '').isoformat() if user and user.get('created_at') else ''
        })

    return jsonify({
        'code': 200,
        'team_name': team.get('team_name', ''),
        'list': members,
        'total': len(members)
    })


@admin_bp.route('/blacklist_user', methods=['POST'])
@admin_required
def blacklist_user():
    """
    拉黑用户（禁止访问指定团队）

    Request Body:
        { "team_id": "xxx", "user_id": "xxx", "reason": "违规录音" }
    """
    data = request.get_json(silent=True) or {}
    team_id = data.get('team_id', '')
    user_id = data.get('user_id', '')
    reason = data.get('reason', '').strip()

    if not team_id or not user_id:
        return jsonify({'code': 400, 'message': '缺少 team_id 或 user_id'}), 400

    db = current_app.config['db']
    try:
        team_oid = ObjectId(team_id)
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    # 检查是否已拉黑
    existing = db.blacklist.find_one({'team_id': team_oid, 'user_id': user_id})
    if existing:
        return jsonify({'code': 400, 'message': '该用户已在黑名单中'}), 400

    now = datetime.now(timezone.utc)
    db.blacklist.insert_one({
        'team_id': team_oid,
        'user_id': user_id,
        'reason': reason,
        'created_at': now,
        'created_by': g.admin_user
    })

    logger.success('拉黑用户: team_id={}, user_id={}, reason={}', team_id, user_id, reason)
    return jsonify({'code': 200, 'message': '拉黑成功'})


@admin_bp.route('/unblacklist_user', methods=['POST'])
@admin_required
def unblacklist_user():
    """
    解除拉黑

    Request Body:
        { "team_id": "xxx", "user_id": "xxx" }
    """
    data = request.get_json(silent=True) or {}
    team_id = data.get('team_id', '')
    user_id = data.get('user_id', '')

    if not team_id or not user_id:
        return jsonify({'code': 400, 'message': '缺少 team_id 或 user_id'}), 400

    db = current_app.config['db']
    try:
        team_oid = ObjectId(team_id)
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    result = db.blacklist.delete_one({'team_id': team_oid, 'user_id': user_id})
    if result.deleted_count:
        logger.info('解除拉黑: team_id={}, user_id={}', team_id, user_id)
        return jsonify({'code': 200, 'message': '已解除拉黑'})
    else:
        return jsonify({'code': 404, 'message': '该用户不在黑名单中'}), 404


# ====== 文本数据包导入 ======

@admin_bp.route('/import_texts', methods=['POST'])
@admin_required
def import_texts():
    """
    导入团队文本数据包 (Excel)

    FormData:
        file: Excel 文件 (.xlsx)
        team_id: 团队 ID
    """
    if 'file' not in request.files:
        return jsonify({'code': 400, 'message': '缺少 Excel 文件'}), 400

    team_id = request.form.get('team_id', '')
    if not team_id:
        return jsonify({'code': 400, 'message': '缺少 team_id'}), 400

    db = current_app.config['db']
    try:
        team_oid = ObjectId(team_id)
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    team = db.teams.find_one({'_id': team_oid})
    if not team:
        return jsonify({'code': 404, 'message': '团队不存在'}), 404

    file = request.files['file']
    tmp_path = None
    try:
        import openpyxl
        suffix = '.xlsx'
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        file.save(tmp_path)

        wb = openpyxl.load_workbook(tmp_path, read_only=True)
        ws = wb.active

        docs = []
        now = datetime.now(timezone.utc)
        pkg_order = {}

        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row or len(row) < 2:
                continue
            pkg_id = str(row[0]).strip() if row[0] else ''
            text = str(row[1]).strip() if row[1] else ''
            if not pkg_id or not text:
                continue

            order = pkg_order.get(pkg_id, 0) + 1
            pkg_order[pkg_id] = order

            docs.append({
                'team_id': team_oid,
                'package_id': pkg_id,
                'text': text,
                'order': order,
                'created_at': now
            })

        wb.close()

        if not docs:
            return jsonify({'code': 400, 'message': 'Excel 中没有有效数据'}), 400

        db.text_tasks.delete_many({'team_id': team_oid})
        db.text_tasks.insert_many(docs)

        first_pkg = list(pkg_order.keys())[0]
        first_pkg_size = pkg_order[first_pkg]
        db.teams.update_one({'_id': team_oid}, {'$set': {'packet_size': first_pkg_size, 'updated_at': now}})

        total_pkgs = len(pkg_order)
        total_texts = len(docs)

        logger.success('导入文本: team={}, 包数={}, 文本总数={}, 每包={}条',
                       team.get('team_name'), total_pkgs, total_texts, first_pkg_size)

        return jsonify({
            'code': 200,
            'message': f'导入成功：{total_pkgs} 个包，共 {total_texts} 条文本',
            'package_count': total_pkgs,
            'text_count': total_texts,
            'packet_size': first_pkg_size
        })

    except Exception as e:
        logger.error('Excel 导入失败: {}', str(e))
        return jsonify({'code': 500, 'message': f'导入失败: {str(e)}'}), 500
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


@admin_bp.route('/text_tasks', methods=['GET'])
@admin_required
def list_text_tasks():
    """获取团队的文本任务列表"""
    team_id = request.args.get('team_id', '')
    package_id = request.args.get('package_id', '')

    if not team_id:
        return jsonify({'code': 400, 'message': '缺少 team_id'}), 400

    db = current_app.config['db']
    query = {}
    try:
        query['team_id'] = ObjectId(team_id)
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    if package_id:
        query['package_id'] = package_id

    tasks = list(db.text_tasks.find(query).sort([('package_id', 1), ('order', 1)]))

    packages = {}
    for t in tasks:
        pid = t.get('package_id', '')
        if pid not in packages:
            packages[pid] = []
        packages[pid].append({
            '_id': str(t['_id']),
            'text': t.get('text', ''),
            'order': t.get('order', 0)
        })

    return jsonify({
        'code': 200,
        'packages': packages,
        'package_ids': list(packages.keys()),
        'total': len(tasks)
    })


# ====== 审核管理 ======

@admin_bp.route('/audit_list', methods=['GET'])
@admin_required
def audit_list():
    """多条件筛选获取音频审核列表"""
    db = current_app.config['db']

    query = {}
    team_id = request.args.get('team_id', '')
    packet_id = request.args.get('packet_id', '')
    audit_status = request.args.get('audit_status', '')

    if team_id:
        try:
            query['team_id'] = ObjectId(team_id)
        except Exception:
            pass
    if packet_id:
        try:
            query['packet_id'] = ObjectId(packet_id)
        except Exception:
            pass
    if audit_status:
        query['audit_status'] = audit_status

    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))
    skip = (page - 1) * page_size

    total = db.audio_records.count_documents(query)
    audios = list(
        db.audio_records.find(query)
        .sort('created_at', -1)
        .skip(skip)
        .limit(page_size)
    )

    result = []
    
    # Bulk fetch teams and users to avoid N+1 queries
    team_ids = list(set([a.get('team_id') for a in audios if a.get('team_id')]))
    user_ids = []
    for a in audios:
        if a.get('user_id'):
            try: user_ids.append(ObjectId(a['user_id']))
            except: pass
    user_ids = list(set(user_ids))

    teams_dict = {t['_id']: t for t in db.teams.find({'_id': {'$in': team_ids}})} if team_ids else {}
    users_dict = {str(u['_id']): u for u in db.users.find({'_id': {'$in': user_ids}})} if user_ids else {}

    for a in audios:
        team = teams_dict.get(a.get('team_id'))
        user = users_dict.get(str(a.get('user_id')))

        result.append({
            '_id': str(a['_id']),
            'audio_id': a.get('audio_id', ''),
            'filename': a.get('filename', ''),
            'file_size': a.get('file_size', 0),
            'duration': a.get('duration', 0),
            'text': a.get('text', ''),
            'text_index': a.get('text_index', 0),
            'audit_status': a.get('audit_status', 'pending'),
            'audit_comment': a.get('audit_comment', ''),
            'record_time': a.get('record_time', '').isoformat() if a.get('record_time') else '',
            'audit_time': a.get('audit_time', '').isoformat() if a.get('audit_time') else '',
            'team_name': team.get('team_name', '') if team else '',
            'team_id': str(a.get('team_id', '')),
            'packet_id': str(a.get('packet_id', '')),
            'user_id': str(a.get('user_id', '')),
            'openid': a.get('openid', ''),
            'nickname': user.get('nickname', '') if user else '',
            'audio_url': f'/uploads/{a.get("filename", "")}'
        })

    return jsonify({
        'code': 200,
        'list': result,
        'total': total,
        'page': page,
        'pageSize': page_size
    })


@admin_bp.route('/audit_audio', methods=['PATCH'])
@admin_required
def audit_audio():
    """审核单条音频"""
    data = request.get_json(silent=True) or {}
    record_id = data.get('audio_record_id', '')
    action = data.get('action', '')
    comment = data.get('comment', '')

    if not record_id or action not in ('pass', 'rejected', 're_record'):
        return jsonify({'code': 400, 'message': '参数错误'}), 400

    if action in ('rejected', 're_record') and not comment:
        return jsonify({'code': 400, 'message': '打回或重录时必须填写审核意见'}), 400

    db = current_app.config['db']

    try:
        obj_id = ObjectId(record_id)
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 audio_record_id'}), 400

    audio = db.audio_records.find_one({'_id': obj_id})
    if not audio:
        return jsonify({'code': 404, 'message': '音频记录不存在'}), 404

    now = datetime.now(timezone.utc)
    db.audio_records.update_one(
        {'_id': obj_id},
        {'$set': {
            'audit_status': action,
            'audit_comment': comment,
            'audit_time': now
        }}
    )

    if action == 're_record':
        packet_id = audio.get('packet_id')
        if packet_id:
            db.packets.update_one(
                {'_id': packet_id},
                {'$set': {'status': 'rejected', 'updated_at': now}}
            )

    logger.success('音频审核: id={}, action={}, comment={}', record_id, action, comment[:30])
    return jsonify({'code': 200, 'message': '审核完成'})


@admin_bp.route('/packets', methods=['GET'])
@admin_required
def list_packets():
    """获取包列表"""
    db = current_app.config['db']
    query = {}

    team_id = request.args.get('team_id', '')
    status = request.args.get('status', '')

    if team_id:
        try:
            query['team_id'] = ObjectId(team_id)
        except Exception:
            pass
    if status:
        query['status'] = status

    packets = list(db.packets.find(query).sort('created_at', -1))

    result = []
    for p in packets:
        team = db.teams.find_one({'_id': p.get('team_id')})
        user = db.users.find_one({'_id': ObjectId(p['user_id'])}) if p.get('user_id') else None
        result.append({
            '_id': str(p['_id']),
            'team_name': team.get('team_name', '') if team else '',
            'packet_index': p.get('packet_index', 0),
            'status': p.get('status', ''),
            'audio_count': p.get('audio_count', 0),
            'user_id': p.get('user_id', ''),
            'nickname': user.get('nickname', '') if user else '',
            'submit_time': p.get('submit_time', '').isoformat() if p.get('submit_time') else '',
            'created_at': p.get('created_at', '').isoformat() if p.get('created_at') else ''
        })

    return jsonify({'code': 200, 'list': result, 'total': len(result)})
