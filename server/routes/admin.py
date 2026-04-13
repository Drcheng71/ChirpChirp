# routes/admin.py — 管理后台路由（登录 + 审核 + 用户管理）

import os
import functools
import tempfile
import zipfile
import json
import subprocess
import io
import shutil
from datetime import datetime, timezone, timedelta

import jwt
from flask import Blueprint, request, jsonify, g
from sqlalchemy import func

from config.settings import Config
from config.logger import logger
from models import db, User, Team, Packet, TextTask, AudioRecord, Blacklist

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

    existing = Team.query.filter_by(invite_code=invite_code).first()
    if existing:
        return jsonify({'code': 400, 'message': '邀请码已存在，请换一个'}), 400

    now = datetime.now(timezone.utc)
    team = Team(
        team_name=team_name,
        invite_code=invite_code,
        region=region,
        dialect=dialect,
        packet_size=packet_size,
        created_at=now,
        updated_at=now
    )
    db.session.add(team)
    db.session.commit()

    logger.success('创建团队: name={}, code={}, id={}', team_name, invite_code, team.id)
    return jsonify({
        'code': 200,
        'message': '创建成功',
        'team_id': str(team.id),
        'invite_code': invite_code
    })


@admin_bp.route('/teams', methods=['GET'])
@admin_required
def list_teams():
    """获取团队列表（分页）"""
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))
    
    query = Team.query
    total = query.count()
    teams = query.order_by(Team.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()

    result = []
    for t in teams:
        packet_count = Packet.query.filter_by(team_id=t.id).count()
        audio_count = AudioRecord.query.filter_by(team_id=t.id).count()
        member_count = db.session.query(func.count(func.distinct(Packet.user_id))) \
            .filter(Packet.team_id == t.id).scalar() or 0

        # Task statistics calculation
        total_tasks = db.session.query(func.count(func.distinct(TextTask.package_id))) \
            .filter(TextTask.team_id == t.id).scalar() or 0

        claimed_pkg_ids = db.session.query(func.count(func.distinct(Packet.package_id))) \
            .filter(Packet.team_id == t.id, Packet.package_id.isnot(None)).scalar() or 0
        unclaimed_tasks = max(0, total_tasks - claimed_pkg_ids)

        recording_tasks = Packet.query.filter_by(team_id=t.id, status='recording').count()
        submitted_tasks = Packet.query.filter_by(team_id=t.id, status='submitted').count()
        approved_tasks = Packet.query.filter_by(team_id=t.id, status='approved').count()

        result.append({
            '_id': str(t.id),
            'team_name': t.team_name,
            'invite_code': t.invite_code,
            'region': t.region,
            'dialect': t.dialect,
            'packet_size': t.packet_size,
            'packet_count': packet_count,
            'audio_count': audio_count,
            'member_count': member_count,
            'total_tasks': total_tasks,
            'unclaimed_tasks': unclaimed_tasks,
            'recording_tasks': recording_tasks,
            'submitted_tasks': submitted_tasks,
            'approved_tasks': approved_tasks,
            'created_at': t.created_at.isoformat() if t.created_at else ''
        })

    return jsonify({
        'code': 200, 
        'list': result, 
        'total': total,
        'page': page,
        'pageSize': page_size
    })


@admin_bp.route('/delete_team', methods=['DELETE'])
@admin_required
def delete_team():
    """删除团队"""
    team_id = request.args.get('team_id', '')
    if not team_id:
        return jsonify({'code': 400, 'message': '缺少 team_id'}), 400

    try:
        team = Team.query.get(int(team_id))
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    if not team:
        return jsonify({'code': 404, 'message': '团队不存在'}), 404

    db.session.delete(team)
    db.session.commit()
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
    join_date = request.args.get('date', '')

    query_filters = {}
    team = None
    team_id_int = None

    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))

    if team_id:
        try:
            team_id_int = int(team_id)
        except (ValueError, TypeError):
            return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

        team = Team.query.get(team_id_int)

    # 获取参与者的 user_id (带分页)，需要 join User 表以便支持日期筛选
    user_id_query = db.session.query(Packet.user_id)
    if team_id_int:
        user_id_query = user_id_query.filter(Packet.team_id == team_id_int)
        
    user_id_query = user_id_query.join(User, Packet.user_id == User.id)
    
    if join_date:
        try:
            date_obj = datetime.strptime(join_date, '%Y-%m-%d').date()
            user_id_query = user_id_query.filter(func.date(User.created_at) == date_obj)
        except ValueError:
            pass
            
    user_id_query = user_id_query.distinct()
    
    total = user_id_query.count()
    user_ids = [row[0] for row in user_id_query.offset((page - 1) * page_size).limit(page_size).all()]

    # Bulk fetch users
    users_dict = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    # Bulk fetch teams to map user to all their teams
    user_packets = Packet.query.filter(Packet.user_id.in_(user_ids)).all() if user_ids else []
    user_teams_map = {}
    team_ids_to_fetch = set()
    for p in user_packets:
        if p.user_id not in user_teams_map:
            user_teams_map[p.user_id] = set()
        user_teams_map[p.user_id].add(p.team_id)
        team_ids_to_fetch.add(p.team_id)
        
    teams_dict = {t.id: t for t in Team.query.filter(Team.id.in_(team_ids_to_fetch)).all()} if team_ids_to_fetch else {}

    members = []
    for uid in user_ids:
        user = users_dict.get(uid)

        # 统计该用户在当前查询上下文的包数和音频数
        pkt_query = Packet.query.filter_by(user_id=uid)
        audio_query = AudioRecord.query.filter_by(user_id=uid)
        if team_id_int:
            pkt_query = pkt_query.filter_by(team_id=team_id_int)
            audio_query = audio_query.filter_by(team_id=team_id_int)

        pkt_count = pkt_query.count()
        audio_count = audio_query.count()

        # 检查是否被拉黑
        is_blacklisted = False
        if team_id_int:
            is_blacklisted = Blacklist.query.filter_by(
                team_id=team_id_int, user_id=uid
            ).first() is not None
            team_name_str = team.team_name if team else ""
        else:
            u_team_ids = user_teams_map.get(uid, set())
            team_name_str = ", ".join([teams_dict[tid].team_name for tid in u_team_ids if tid in teams_dict])
            if not team_name_str:
                team_name_str = "无"

        # 昵称兜底
        nickname = user.nickname
        if not nickname:
            nickname = f"用户_{user.openid[-4:]}" if user and user.openid else "未知用户"

        members.append({
            'user_id': uid,
            'team_id': str(team_id_int) if team_id_int else '',
            'team_name': team_name_str,
            'openid': (user.openid[:12] + '...') if user and user.openid else '-',
            'nickname': nickname,
            'avatar_url': user.avatar_url if user else '',
            'packets_claimed': pkt_count,
            'audio_submitted': audio_count,
            'is_blacklisted': is_blacklisted,
            'joined_at': user.created_at.isoformat() if user and user.created_at else ''
        })

    return jsonify({
        'code': 200,
        'team_name': team.team_name if team else '全部团队',
        'list': members,
        'total': total,
        'page': page,
        'pageSize': page_size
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

    try:
        team_id_int = int(team_id)
        user_id_int = int(user_id)
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 team_id 或 user_id'}), 400

    # 检查是否已拉黑
    existing = Blacklist.query.filter_by(team_id=team_id_int, user_id=user_id_int).first()
    if existing:
        return jsonify({'code': 400, 'message': '该用户已在黑名单中'}), 400

    now = datetime.now(timezone.utc)
    bl = Blacklist(
        team_id=team_id_int,
        user_id=user_id_int,
        reason=reason,
        created_at=now,
        created_by=g.admin_user
    )
    db.session.add(bl)
    db.session.commit()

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

    try:
        team_id_int = int(team_id)
        user_id_int = int(user_id)
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 team_id 或 user_id'}), 400

    bl = Blacklist.query.filter_by(team_id=team_id_int, user_id=user_id_int).first()
    if bl:
        db.session.delete(bl)
        db.session.commit()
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

    try:
        team_id_int = int(team_id)
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    team = Team.query.get(team_id_int)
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

            docs.append(TextTask(
                team_id=team_id_int,
                package_id=pkg_id,
                text=text,
                order=order,
                created_at=now
            ))

        wb.close()

        if not docs:
            return jsonify({'code': 400, 'message': 'Excel 中没有有效数据'}), 400

        # 删除旧数据
        TextTask.query.filter_by(team_id=team_id_int).delete()
        db.session.add_all(docs)

        first_pkg = list(pkg_order.keys())[0]
        first_pkg_size = pkg_order[first_pkg]
        team.packet_size = first_pkg_size
        team.updated_at = now
        db.session.commit()

        total_pkgs = len(pkg_order)
        total_texts = len(docs)

        logger.success('导入文本: team={}, 包数={}, 文本总数={}, 每包={}条',
                       team.team_name, total_pkgs, total_texts, first_pkg_size)

        return jsonify({
            'code': 200,
            'message': f'导入成功：{total_pkgs} 个包，共 {total_texts} 条文本',
            'package_count': total_pkgs,
            'text_count': total_texts,
            'packet_size': first_pkg_size
        })

    except Exception as e:
        db.session.rollback()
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

    try:
        team_id_int = int(team_id)
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 team_id'}), 400

    query = TextTask.query.filter_by(team_id=team_id_int)
    if package_id:
        query = query.filter_by(package_id=package_id)

    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 50))  # 文本列表的 pageSize 可以大些

    total = query.count()
    tasks = query.order_by(TextTask.package_id, TextTask.order) \
                 .offset((page - 1) * page_size) \
                 .limit(page_size) \
                 .all()

    packages = {}
    for t in tasks:
        pid = t.package_id
        if pid not in packages:
            packages[pid] = []
        packages[pid].append({
            '_id': str(t.id),
            'text': t.text,
            'order': t.order
        })

    return jsonify({
        'code': 200,
        'team_id': str(team_id_int),
        'packages': packages,
        'package_ids': list(packages.keys()),
        'total': total,
        'page': page,
        'pageSize': page_size
    })


# ====== 审核管理 ======

@admin_bp.route('/audit_list', methods=['GET'])
@admin_required
def audit_list():
    """多条件筛选获取音频审核列表"""

    query = db.session.query(AudioRecord).join(User, AudioRecord.user_id == User.id)
    team_id = request.args.get('team_id', '')
    packet_id = request.args.get('packet_id', '')
    audit_status = request.args.get('audit_status', '')
    phone = request.args.get('phone', '')
    date_str = request.args.get('date', '')

    if team_id:
        try:
            query = query.filter(AudioRecord.team_id == int(team_id))
        except (ValueError, TypeError):
            pass
    if packet_id:
        try:
            query = query.filter(AudioRecord.packet_id == int(packet_id))
        except (ValueError, TypeError):
            pass
    if audit_status:
        query = query.filter(AudioRecord.audit_status == audit_status)
    if phone:
        query = query.filter(User.phone.like(f'%{phone}%'))
    if date_str:
        try:
            dt = datetime.strptime(date_str, '%Y-%m-%d')
            start_of_day = dt.replace(tzinfo=timezone.utc)
            end_of_day = start_of_day + timedelta(days=1)
            query = query.filter(AudioRecord.created_at >= start_of_day, AudioRecord.created_at < end_of_day)
        except ValueError:
            pass

    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))

    total = query.count()
    audios = query.order_by(AudioRecord.created_at.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()

    # Bulk fetch teams and users
    team_ids = list(set([a.team_id for a in audios if a.team_id]))
    user_ids = list(set([a.user_id for a in audios if a.user_id]))

    teams_dict = {t.id: t for t in Team.query.filter(Team.id.in_(team_ids)).all()} if team_ids else {}
    users_dict = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    result = []
    for a in audios:
        team = teams_dict.get(a.team_id)
        user = users_dict.get(a.user_id)

        result.append({
            '_id': str(a.id),
            'audio_id': a.audio_id,
            'filename': a.filename,
            'file_size': a.file_size,
            'duration': a.duration,
            'text': a.text,
            'text_index': a.text_index,
            'clip_start': a.clip_start,
            'clip_end': a.clip_end,
            'audit_status': a.audit_status,
            'audit_comment': a.audit_comment,
            'record_time': a.record_time.isoformat() if a.record_time else '',
            'audit_time': a.audit_time.isoformat() if a.audit_time else '',
            'team_name': team.team_name if team else '',
            'team_id': str(a.team_id),
            'packet_id': str(a.packet_id),
            'user_id': str(a.user_id),
            'openid': a.openid,
            'nickname': user.nickname if user else '',
            'phone': user.phone if user else '',
            'audio_url': f'/uploads/{a.filename}'
        })

    return jsonify({
        'code': 200,
        'list': result,
        'total': total,
        'page': page,
        'pageSize': page_size
    })


@admin_bp.route('/export_audit', methods=['GET'])
@admin_required
def export_audit():
    """导出音频和元数据记录（ZIP格式）"""
    from flask import send_file
    
    query = db.session.query(AudioRecord).join(User, AudioRecord.user_id == User.id)
    team_id = request.args.get('team_id', '')
    packet_id = request.args.get('packet_id', '')
    audit_status = request.args.get('audit_status', '')
    phone = request.args.get('phone', '')
    date_str = request.args.get('date', '')

    if team_id:
        try:
            query = query.filter(AudioRecord.team_id == int(team_id))
        except (ValueError, TypeError):
            pass
    if packet_id:
        try:
            query = query.filter(AudioRecord.packet_id == int(packet_id))
        except (ValueError, TypeError):
            pass
    if audit_status:
        query = query.filter(AudioRecord.audit_status == audit_status)
    if phone:
        query = query.filter(User.phone.like(f'%{phone}%'))
    if date_str:
        try:
            dt = datetime.strptime(date_str, '%Y-%m-%d')
            start_of_day = dt.replace(tzinfo=timezone.utc)
            end_of_day = start_of_day + timedelta(days=1)
            query = query.filter(AudioRecord.created_at >= start_of_day, AudioRecord.created_at < end_of_day)
        except ValueError:
            pass

    audios = query.order_by(AudioRecord.created_at.asc()).all()
    if not audios:
        return jsonify({'code': 404, 'message': '没有符合条件的数据可导出'}), 404

    team_ids = list(set([a.team_id for a in audios if a.team_id]))
    users_dict = {u.id: u for u in User.query.filter(User.id.in_(list(set(a.user_id for a in audios)))).all()}
    teams_dict = {t.id: t for t in Team.query.filter(Team.id.in_(team_ids)).all()}

    # 创建一个临时目录放入导出文件
    work_dir = tempfile.mkdtemp(prefix='export_')
    zip_path = os.path.join(work_dir, 'export.zip')
    
    try:
        jsonl_lines = []
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for a in audios:
                team = teams_dict.get(a.team_id)
                user = users_dict.get(a.user_id)
                
                # 原始音频路径
                if not a.filename:
                    continue
                source_audio = os.path.join(Config.UPLOAD_DIR, a.filename)
                if not os.path.exists(source_audio):
                    logger.warning(f"Audio file missing: {source_audio}")
                    continue

                # 转码为 wav
                audio_id_str = a.audio_id.replace('-', '_')
                wav_filename = f'{audio_id_str}.wav'
                target_wav_rel = os.path.join('audio', f'team_{a.team_id}', wav_filename)
                target_wav_abs = os.path.join(work_dir, target_wav_rel)
                
                os.makedirs(os.path.dirname(target_wav_abs), exist_ok=True)
                
                # 使用FFMPEG转换音频 (mono, 44.1kHz, 16bit) => wav PCM 16bit
                subprocess.run(['ffmpeg', '-y', '-i', source_audio, '-acodec', 'pcm_s16le', '-ac', '1', target_wav_abs], 
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                
                if not os.path.exists(target_wav_abs):
                    logger.warning(f"FFMPEG conversion failed: {target_wav_abs}")
                    continue # Converter failed
                
                # 解析持续时间
                duration_sec = a.duration / 1000.0 if a.duration else 0.0
                
                # 解析 clip_start 和 clip_end (XX.XX.XX 分.秒.百分秒)
                start_time = 0.0
                end_time = duration_sec
                if a.clip_start and a.clip_end:
                    try:
                        stm, sts, stcs = map(int, a.clip_start.split('.'))
                        start_time = stm * 60 + sts + stcs / 100.0
                        etm, ets, etcs = map(int, a.clip_end.split('.'))
                        end_time = etm * 60 + ets + etcs / 100.0
                    except:
                        pass
                
                meta = {
                    "audio_id": audio_id_str,
                    "audio_path": target_wav_rel.replace('\\', '/'),
                    "duration": round(duration_sec, 3),
                    "segments": [{
                        "start_time": round(start_time, 3),
                        "end_time": round(end_time, 3),
                        "transcript": a.text or "",
                        "extra_info": {
                            "language": team.dialect if team else "",
                            "gender": user.gender if (user and user.gender) else "未知",
                            "area": user.area if (user and user.area) else "未知"
                        }
                    }]
                }
                jsonl_lines.append(json.dumps(meta, ensure_ascii=False))
                zf.write(target_wav_abs, target_wav_rel)
                
            # 把 jsonl 也放进 zip
            zf.writestr('metadata.jsonl', '\n'.join(jsonl_lines).encode('utf-8'))
            
        # 发送zip并清理临时文件夹 (使用 send_file 流式处理完毕再清理稍微麻烦，我们可以放在后台任务或使用 Response)
        # 为简单起见，可以直接使用 send_file。由于 Flask 在发送完文件前不能删除，可以使用 after_request 或者依赖系统定时清理 /tmp
        
        return send_file(zip_path, as_attachment=True, download_name=f'export_{int(datetime.now().timestamp())}.zip')
    except Exception as e:
        logger.error('导出失败: {}', e)
        return jsonify({'code': 500, 'message': '导出过程中发生错误'}), 500
        



@admin_bp.route('/audit_audio', methods=['POST', 'PATCH'])
@admin_required
def audit_audio():
    """审核单条音频"""
    data = request.get_json(silent=True) or {}
    # 兼容前端传入的 record_id 或 audio_record_id
    record_id = data.get('record_id') or data.get('audio_record_id', '')
    # 兼容前端传入的 status 或 action
    action = data.get('status') or data.get('action', '')
    comment = data.get('comment', '')

    if not record_id or action not in ('pass', 'rejected', 're_record'):
        return jsonify({'code': 400, 'message': '参数错误'}), 400

    if action in ('rejected', 're_record') and not comment:
        return jsonify({'code': 400, 'message': '打回或重录时必须填写审核意见'}), 400

    try:
        audio = AudioRecord.query.get(int(record_id))
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 audio_record_id'}), 400

    if not audio:
        return jsonify({'code': 404, 'message': '音频记录不存在'}), 404

    now = datetime.now(timezone.utc)
    audio.audit_status = action
    audio.audit_comment = comment
    audio.audit_time = now

    if action == 're_record':
        packet = Packet.query.get(audio.packet_id)
        if packet:
            packet.status = 'rejected'
            packet.updated_at = now

    db.session.commit()

    logger.success('音频审核: id={}, action={}, comment={}', record_id, action, comment[:30])
    return jsonify({'code': 200, 'message': '审核完成'})


@admin_bp.route('/packets', methods=['GET'])
@admin_required
def list_packets():
    """获取包列表"""
    query = Packet.query

    team_id = request.args.get('team_id', '')
    status = request.args.get('status', '')

    if team_id:
        try:
            query = query.filter(Packet.team_id == int(team_id))
        except (ValueError, TypeError):
            pass
    if status:
        query = query.filter(Packet.status == status)

    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))

    total = query.count()
    packets = query.order_by(Packet.created_at.desc()) \
                   .offset((page - 1) * page_size) \
                   .limit(page_size) \
                   .all()

    # Bulk fetch teams and users to avoid N+1
    team_ids = list(set([p.team_id for p in packets]))
    user_ids = list(set([p.user_id for p in packets]))

    teams_dict = {t.id: t for t in Team.query.filter(Team.id.in_(team_ids)).all()} if team_ids else {}
    users_dict = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    result = []
    for p in packets:
        team = teams_dict.get(p.team_id)
        user = users_dict.get(p.user_id)
        result.append({
            '_id': str(p.id),
            'team_name': team.team_name if team else '',
            'packet_index': p.packet_index,
            'status': p.status,
            'audio_count': p.audio_count,
            'user_id': str(p.user_id),
            'nickname': user.nickname if user else '',
            'submit_time': p.submit_time.isoformat() if p.submit_time else '',
            'created_at': p.created_at.isoformat() if p.created_at else ''
        })

    return jsonify({
        'code': 200, 
        'list': result, 
        'total': total,
        'page': page,
        'pageSize': page_size
    })
