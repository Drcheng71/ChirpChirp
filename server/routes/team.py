# routes/team.py — 团队任务路由（用户端）

import os
import uuid
from datetime import datetime, timezone

from flask import Blueprint, request, jsonify, g
from sqlalchemy import func

from middleware.auth import login_required
from config.settings import Config
from config.logger import logger
from models import db, Team, Packet, TextTask, AudioRecord, Blacklist, User

team_bp = Blueprint('team', __name__, url_prefix='/api/team')


@team_bp.route('/dialects', methods=['GET'])
@login_required
def list_dialects():
    """
    获取所有可用方言列表（去重），及对应团队的简要信息

    Response:
        { "code": 200, "list": [{ "dialect": "客家话", "teams": [{...}] }] }
    """
    teams = Team.query.all()

    dialect_map = {}
    for t in teams:
        d = (t.dialect or '').strip()
        if not d:
            continue
        if d not in dialect_map:
            dialect_map[d] = []
        dialect_map[d].append({
            '_id': str(t.id),
            'team_name': t.team_name,
            'region': t.region,
            'invite_code': t.invite_code,
            'packet_size': t.packet_size
        })

    result = [{'dialect': k, 'teams': v} for k, v in dialect_map.items()]
    return jsonify({'code': 200, 'list': result})


@team_bp.route('/join', methods=['POST'])
@login_required
def join_team():
    """
    通过邀请码 + 团队名称加入团队，自动创建首个 Packet

    Request Body:
        { "invite_code": "ABC123", "team_name": "重庆话牛逼" }

    Response:
        { "code": 200, "team": {...}, "packet": {...} }
    """
    data = request.get_json(silent=True) or {}
    invite_code = data.get('invite_code', '').strip().upper()
    team_name = data.get('team_name', '').strip()

    if not invite_code:
        return jsonify({'code': 400, 'message': '请输入邀请码'}), 400

    if not team_name:
        return jsonify({'code': 400, 'message': '请输入团队名称'}), 400

    # 查找团队 — 同时匹配邀请码和团队名称
    team = Team.query.filter_by(invite_code=invite_code).first()
    if not team:
        logger.warning('无效的邀请码: {} | user_id={}', invite_code, g.user_id)
        return jsonify({'code': 404, 'message': '邀请码无效，请检查后重试'}), 404

    # 验证团队名称是否匹配
    if team.team_name != team_name:
        logger.warning('团队名称不匹配: code={} expected={} got={} | user_id={}',
                       invite_code, team.team_name, team_name, g.user_id)
        return jsonify({'code': 400, 'message': '团队名称与邀请码不匹配'}), 400

    team_id = team.id

    # 检查用户是否被拉黑
    blacklisted = Blacklist.query.filter_by(team_id=team_id, user_id=g.user_id).first()
    if blacklisted:
        logger.warning('被拉黑用户尝试加入: team_id={} | user_id={}', team_id, g.user_id)
        return jsonify({'code': 403, 'message': '您已被该团队管理员拉黑，无法参与录制'}), 403

    # 检查是否已有进行中的 Packet（同一团队同一用户）
    existing_packet = Packet.query.filter_by(
        team_id=team_id,
        user_id=g.user_id,
        status='recording'
    ).first()

    if existing_packet:
        logger.info('用户已有进行中的包: packet_id={} | user_id={}',
                     existing_packet.id, g.user_id)
        return jsonify({
            'code': 200,
            'message': '继续录制',
            'team': _serialize_team(team),
            'packet': _serialize_packet(existing_packet)
        })

    # 计算用户在该团队的第几个包
    packet_count = Packet.query.filter_by(
        team_id=team_id,
        user_id=g.user_id
    ).count()

    # 分配 package_id：查找该团队的文本数据包，选一个尚未被分配的
    assigned_package_id = None
    all_text_pkg_ids = [row[0] for row in
                        db.session.query(TextTask.package_id)
                        .filter_by(team_id=team_id)
                        .distinct().all()]

    if all_text_pkg_ids:
        # 查找已经被分配的 package_id
        used_pkg_ids = [row[0] for row in
                        db.session.query(Packet.package_id)
                        .filter(Packet.team_id == team_id, Packet.package_id.isnot(None))
                        .distinct().all()]
        available = [p for p in all_text_pkg_ids if p not in used_pkg_ids]
        if available:
            assigned_package_id = available[0]
        else:
            # 所有包都已分配过，允许重复分配
            assigned_package_id = all_text_pkg_ids[packet_count % len(all_text_pkg_ids)]

    # 创建新 Packet
    now = datetime.now(timezone.utc)
    packet = Packet(
        team_id=team_id,
        user_id=g.user_id,
        openid=g.openid,
        packet_index=packet_count + 1,
        package_id=assigned_package_id,
        status='recording',
        audio_count=0,
        submit_time=None,
        created_at=now,
        updated_at=now
    )
    db.session.add(packet)
    db.session.commit()

    logger.success('用户加入团队: team={}, packet_id={}, package_id={}, user_id={}',
                   team.team_name, packet.id, assigned_package_id, g.user_id)

    return jsonify({
        'code': 200,
        'message': '加入成功',
        'team': _serialize_team(team),
        'packet': _serialize_packet(packet)
    })


@team_bp.route('/current', methods=['GET'])
@login_required
def get_current():
    """
    获取当前团队和录制进度（通过 packet_id）

    Query Params:
        packet_id: 包 ID
    """
    packet_id = request.args.get('packet_id', '')
    if not packet_id:
        return jsonify({'code': 400, 'message': '缺少 packet_id'}), 400

    try:
        packet = Packet.query.filter_by(id=int(packet_id), user_id=g.user_id).first()
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 packet_id'}), 400

    if not packet:
        return jsonify({'code': 404, 'message': '未找到录制包'}), 404

    team = Team.query.get(packet.team_id)

    # 获取该包下的所有音频
    audios = AudioRecord.query.filter_by(packet_id=packet.id) \
        .order_by(AudioRecord.created_at.asc()).all()

    # 获取该包对应的文本任务列表
    texts = []
    pkg_id = packet.package_id
    if pkg_id:
        text_docs = TextTask.query.filter_by(
            team_id=packet.team_id, package_id=pkg_id
        ).order_by(TextTask.order.asc()).all()
        texts = [{'order': t.order, 'text': t.text} for t in text_docs]

    return jsonify({
        'code': 200,
        'team': _serialize_team(team) if team else None,
        'packet': _serialize_packet(packet),
        'audios': [_serialize_audio(a) for a in audios],
        'texts': texts
    })


@team_bp.route('/upload_audio', methods=['POST'])
@login_required
def upload_team_audio():
    """
    上传团队任务的单条音频

    FormData:
        file: 音频文件
        packet_id: 包 ID
        audio_id: 前端生成的 UUID
        duration: 时长(ms)
        clip_start: 开始时间戳 (XX.XX.XX)
        clip_end: 结束时间戳 (XX.XX.XX)
    """
    if 'file' not in request.files:
        return jsonify({'code': 400, 'message': '缺少音频文件'}), 400

    packet_id = request.form.get('packet_id', '')
    audio_uuid = request.form.get('audio_id', '') or str(uuid.uuid4())

    try:
        duration = int(float(request.form.get('duration', 0)))
    except (TypeError, ValueError):
        duration = 0

    try:
        text_index = int(float(request.form.get('text_index', 0)))
    except (TypeError, ValueError):
        text_index = 0

    text_content = request.form.get('text', '')
    clip_start = request.form.get('clip_start', '')
    clip_end = request.form.get('clip_end', '')

    if not packet_id:
        return jsonify({'code': 400, 'message': '缺少 packet_id'}), 400

    try:
        packet = Packet.query.filter_by(id=int(packet_id), user_id=g.user_id).first()
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 packet_id'}), 400

    if not packet:
        return jsonify({'code': 404, 'message': '未找到录制包'}), 404

    if packet.status != 'recording':
        return jsonify({'code': 400, 'message': '该包已提交，不能继续录制'}), 400

    team = Team.query.get(packet.team_id)
    packet_size = team.packet_size if team else 10

    # 保存文件
    file = request.files['file']
    original_name = file.filename or 'audio.mp3'
    ext = original_name.rsplit('.', 1)[1].lower() if '.' in original_name else 'mp3'
    if ext not in Config.ALLOWED_EXTENSIONS:
        ext = 'mp3'
    unique_name = f"team_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"

    # 按照方言、任务包组织存储路径
    dialect = team.dialect if team and team.dialect else 'unknown_dialect'
    sub_dir = os.path.join(dialect, str(packet.id))
    full_upload_dir = os.path.join(Config.UPLOAD_DIR, sub_dir)
    
    os.makedirs(full_upload_dir, exist_ok=True)
    file_path = os.path.join(full_upload_dir, unique_name)
    file.save(file_path)
    file_size = os.path.getsize(file_path)

    # 存入数据库的文件名包含相对相对路径，方便拼接 URL
    relative_filename = os.path.join(sub_dir, unique_name).replace('\\', '/')

    # 如果前端没传 text，从 text_tasks 查找
    if not text_content and text_index > 0:
        pkg_id = packet.package_id
        if pkg_id:
            text_doc = TextTask.query.filter_by(
                team_id=packet.team_id,
                package_id=pkg_id,
                order=text_index
            ).first()
            if text_doc:
                text_content = text_doc.text

    now = datetime.now(timezone.utc)

    # 检查是否是重录 (覆盖已有的 text_index)
    existing_audio = AudioRecord.query.filter_by(
        packet_id=packet.id,
        text_index=text_index
    ).first()

    if existing_audio:
        # 重录逻辑：删除旧文件，更新记录，不增加 audio_count
        old_path = existing_audio.file_path
        if old_path and os.path.exists(old_path):
            try:
                os.remove(old_path)
            except Exception as e:
                logger.warning(f"无法删除旧音频文件 {old_path}: {e}")

        existing_audio.audio_id = audio_uuid
        existing_audio.filename = relative_filename
        existing_audio.file_path = file_path
        existing_audio.file_size = file_size
        existing_audio.duration = duration
        existing_audio.text = text_content
        existing_audio.clip_start = clip_start
        existing_audio.clip_end = clip_end
        existing_audio.record_time = now
        existing_audio.audit_status = 'pending'
        existing_audio.audit_comment = ''

        packet.status = 'recording'
        packet.updated_at = now
        db.session.commit()

        logger.success('团队音频重录: packet={} | old_audio={} | new_audio={}',
                       packet.id, existing_audio.id, audio_uuid)

        new_count = packet.audio_count
    else:
        # 新增逻辑：检查是否已满，保存新记录
        if packet.audio_count >= packet_size:
            # 删掉刚刚保存的文件
            if os.path.exists(file_path):
                os.remove(file_path)
            return jsonify({'code': 400, 'message': f'该包已满 {packet_size} 条'}), 400

        audio_doc = AudioRecord(
            audio_id=audio_uuid,
            packet_id=packet.id,
            team_id=packet.team_id,
            user_id=g.user_id,
            openid=g.openid,
            filename=relative_filename,
            file_path=file_path,
            file_size=file_size,
            duration=duration,
            text=text_content,
            text_index=text_index,
            clip_start=clip_start,
            clip_end=clip_end,
            record_time=now,
            audit_status='pending',
            audit_comment='',
            audit_time=None,
            created_at=now
        )
        db.session.add(audio_doc)

        # 更新 Packet 计数
        packet.audio_count = packet.audio_count + 1
        packet.status = 'recording'
        packet.updated_at = now
        db.session.commit()

        new_count = packet.audio_count
        logger.success('团队音频上传: {}/{} | packet={} | audio_id={} | user_id={}',
                       new_count, packet_size, packet.id, audio_uuid, g.user_id)

    return jsonify({
        'code': 200,
        'message': f'上传成功 ({new_count}/{packet_size})',
        'audio_count': new_count,
        'packet_size': packet_size,
        'audio_id': audio_uuid
    })


@team_bp.route('/submit_packet', methods=['POST'])
@login_required
def submit_packet():
    """
    提交一个录制包

    Request Body:
        { "packet_id": "xxx" }
    """
    data = request.get_json(silent=True) or {}
    packet_id = data.get('packet_id', '')

    if not packet_id:
        return jsonify({'code': 400, 'message': '缺少 packet_id'}), 400

    try:
        packet = Packet.query.filter_by(id=int(packet_id), user_id=g.user_id).first()
    except (ValueError, TypeError):
        return jsonify({'code': 400, 'message': '无效的 packet_id'}), 400

    if not packet:
        return jsonify({'code': 404, 'message': '未找到录制包'}), 404

    if packet.status != 'recording':
        return jsonify({'code': 400, 'message': '该包状态不可提交'}), 400

    team = Team.query.get(packet.team_id)
    packet_size = team.packet_size if team else 10

    if packet.audio_count < packet_size:
        return jsonify({
            'code': 400,
            'message': f'尚未录满 {packet_size} 条，当前 {packet.audio_count} 条'
        }), 400

    now = datetime.now(timezone.utc)
    packet.status = 'submitted'
    packet.submit_time = now
    packet.updated_at = now
    db.session.commit()

    logger.success('包已提交: packet_id={} | user_id={}', packet.id, g.user_id)

    return jsonify({'code': 200, 'message': '提交成功，等待审核'})


@team_bp.route('/my_audios', methods=['GET'])
@login_required
def my_audios():
    """
    获取当前用户所有团队录音记录（分页）

    Query Params:
        page: 页码 (默认 1)
        pageSize: 每页条数 (默认 20)

    Response:
        { "code": 200, "list": [...], "total": N }
    """
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))

    query = AudioRecord.query.filter_by(user_id=g.user_id)
    total = query.count()
    audios = query.order_by(AudioRecord.record_time.desc()) \
        .offset((page - 1) * page_size) \
        .limit(page_size) \
        .all()

    # 预加载团队信息
    team_ids = list(set([a.team_id for a in audios]))
    teams_dict = {t.id: t for t in Team.query.filter(Team.id.in_(team_ids)).all()} if team_ids else {}

    items = []
    for a in audios:
        team = teams_dict.get(a.team_id)
        items.append({
            '_id': str(a.id),
            'audio_id': a.audio_id,
            'text': a.text,
            'text_index': a.text_index,
            'duration': a.duration,
            'file_size': a.file_size,
            'filename': a.filename,
            'clip_start': a.clip_start,
            'clip_end': a.clip_end,
            'audit_status': a.audit_status,
            'audit_comment': a.audit_comment,
            'team_name': team.team_name if team else '',
            'dialect': team.dialect if team else '',
            'record_time': a.record_time.isoformat() if a.record_time else ''
        })

    return jsonify({
        'code': 200,
        'list': items,
        'total': total,
        'page': page,
        'pageSize': page_size
    })


@team_bp.route('/my_packets', methods=['GET'])
@login_required
def my_packets():
    """获取我在所有团队的录制包"""
    packets = Packet.query.filter_by(user_id=g.user_id) \
        .order_by(Packet.created_at.desc()).all()

    result = []
    for p in packets:
        team = Team.query.get(p.team_id)
        result.append({
            **_serialize_packet(p),
            'team': _serialize_team(team) if team else None
        })

    return jsonify({'code': 200, 'list': result, 'total': len(result)})


# ====== 序列化助手 ======

def _serialize_team(team):
    if not team:
        return None
    return {
        '_id': str(team.id),
        'team_name': team.team_name,
        'invite_code': team.invite_code,
        'region': team.region,
        'dialect': team.dialect,
        'packet_size': team.packet_size
    }


def _serialize_packet(packet):
    if not packet:
        return None
    return {
        '_id': str(packet.id),
        'team_id': str(packet.team_id),
        'packet_index': packet.packet_index,
        'package_id': packet.package_id or '',
        'status': packet.status,
        'audio_count': packet.audio_count,
        'submit_time': packet.submit_time.isoformat() if packet.submit_time else None,
        'created_at': packet.created_at.isoformat() if packet.created_at else None
    }


def _serialize_audio(audio):
    if not audio:
        return None
    return {
        '_id': str(audio.id),
        'audio_id': audio.audio_id,
        'duration': audio.duration,
        'text': audio.text,
        'text_index': audio.text_index,
        'clip_start': audio.clip_start,
        'clip_end': audio.clip_end,
        'audit_status': audio.audit_status,
        'audit_comment': audio.audit_comment,
        'record_time': audio.record_time.isoformat() if audio.record_time else None
    }
