# routes/team.py — 团队任务路由（用户端）

import os
import uuid
from datetime import datetime, timezone

from flask import Blueprint, request, jsonify, g, current_app
from bson import ObjectId

from middleware.auth import login_required
from config.settings import Config
from config.logger import logger

team_bp = Blueprint('team', __name__, url_prefix='/api/team')


@team_bp.route('/dialects', methods=['GET'])
@login_required
def list_dialects():
    """
    获取所有可用方言列表（去重），及对应团队的简要信息

    Response:
        { "code": 200, "list": [{ "dialect": "客家话", "teams": [{"_id":..., "team_name":...}] }] }
    """
    db = current_app.config['db']
    teams = list(db.teams.find({}, {'team_name': 1, 'dialect': 1, 'region': 1, 'invite_code': 1, 'packet_size': 1}))

    dialect_map = {}
    for t in teams:
        d = t.get('dialect', '').strip()
        if not d:
            continue
        if d not in dialect_map:
            dialect_map[d] = []
        dialect_map[d].append({
            '_id': str(t['_id']),
            'team_name': t.get('team_name', ''),
            'region': t.get('region', ''),
            'invite_code': t.get('invite_code', ''),
            'packet_size': t.get('packet_size', 10)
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

    db = current_app.config['db']

    # 查找团队 — 同时匹配邀请码和团队名称
    team = db.teams.find_one({'invite_code': invite_code})
    if not team:
        logger.warning('无效的邀请码: {} | user_id={}', invite_code, g.user_id)
        return jsonify({'code': 404, 'message': '邀请码无效，请检查后重试'}), 404

    # 验证团队名称是否匹配
    if team.get('team_name', '') != team_name:
        logger.warning('团队名称不匹配: code={} expected={} got={} | user_id={}',
                       invite_code, team.get('team_name'), team_name, g.user_id)
        return jsonify({'code': 400, 'message': '团队名称与邀请码不匹配'}), 400

    team_id = team['_id']

    # 检查用户是否被拉黑
    blacklisted = db.blacklist.find_one({
        'team_id': team_id,
        'user_id': g.user_id
    })
    if blacklisted:
        logger.warning('被拉黑用户尝试加入: team_id={} | user_id={}', str(team_id), g.user_id)
        return jsonify({'code': 403, 'message': '您已被该团队管理员拉黑，无法参与录制'}), 403

    # 检查是否已有进行中的 Packet（同一团队同一用户）
    existing_packet = db.packets.find_one({
        'team_id': team_id,
        'user_id': g.user_id,
        'status': 'recording'
    })

    if existing_packet:
        logger.info('用户已有进行中的包: packet_id={} | user_id={}',
                     str(existing_packet['_id']), g.user_id)
        return jsonify({
            'code': 200,
            'message': '继续录制',
            'team': _serialize_team(team),
            'packet': _serialize_packet(existing_packet)
        })

    # 计算用户在该团队的第几个包
    packet_count = db.packets.count_documents({
        'team_id': team_id,
        'user_id': g.user_id
    })

    # 分配 package_id：查找该团队的文本数据包，选一个尚未被分配的
    assigned_package_id = None
    all_text_pkg_ids = db.text_tasks.distinct('package_id', {'team_id': team_id})
    if all_text_pkg_ids:
        # 查找已经被分配的 package_id（排除已被其他用户占用的）
        used_pkg_ids = db.packets.distinct('package_id', {
            'team_id': team_id,
            'package_id': {'$ne': None}
        })
        available = [p for p in all_text_pkg_ids if p not in used_pkg_ids]
        if available:
            assigned_package_id = available[0]
        else:
            # 所有包都已分配过，允许重复分配
            assigned_package_id = all_text_pkg_ids[packet_count % len(all_text_pkg_ids)]

    # 创建新 Packet
    now = datetime.now(timezone.utc)
    packet_doc = {
        'team_id': team_id,
        'user_id': g.user_id,
        'openid': g.openid,
        'packet_index': packet_count + 1,
        'package_id': assigned_package_id,
        'status': 'recording',
        'audio_count': 0,
        'submit_time': None,
        'created_at': now,
        'updated_at': now
    }
    result = db.packets.insert_one(packet_doc)
    packet_doc['_id'] = result.inserted_id

    logger.success('用户加入团队: team={}, packet_id={}, package_id={}, user_id={}',
                   team['team_name'], str(result.inserted_id), assigned_package_id, g.user_id)

    return jsonify({
        'code': 200,
        'message': '加入成功',
        'team': _serialize_team(team),
        'packet': _serialize_packet(packet_doc)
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

    db = current_app.config['db']

    try:
        packet = db.packets.find_one({'_id': ObjectId(packet_id), 'user_id': g.user_id})
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 packet_id'}), 400

    if not packet:
        return jsonify({'code': 404, 'message': '未找到录制包'}), 404

    team = db.teams.find_one({'_id': packet['team_id']})

    # 获取该包下的所有音频
    audios = list(db.audio_records.find({'packet_id': packet['_id']}).sort('created_at', 1))

    # 获取该包对应的文本任务列表
    texts = []
    pkg_id = packet.get('package_id')
    if pkg_id:
        text_docs = list(db.text_tasks.find(
            {'team_id': packet['team_id'], 'package_id': pkg_id}
        ).sort('order', 1))
        texts = [{'order': t.get('order', 0), 'text': t.get('text', '')} for t in text_docs]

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

    if not packet_id:
        return jsonify({'code': 400, 'message': '缺少 packet_id'}), 400

    db = current_app.config['db']

    try:
        packet = db.packets.find_one({'_id': ObjectId(packet_id), 'user_id': g.user_id})
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 packet_id'}), 400

    if not packet:
        return jsonify({'code': 404, 'message': '未找到录制包'}), 404

    if packet['status'] != 'recording':
        return jsonify({'code': 400, 'message': '该包已提交，不能继续录制'}), 400

    team = db.teams.find_one({'_id': packet['team_id']})
    packet_size = team.get('packet_size', 10) if team else 10

    # 保存文件
    file = request.files['file']
    original_name = file.filename or 'audio.mp3'
    ext = original_name.rsplit('.', 1)[1].lower() if '.' in original_name else 'mp3'
    if ext not in Config.ALLOWED_EXTENSIONS:
        ext = 'mp3'
    unique_name = f"team_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"

    upload_dir = Config.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, unique_name)
    file.save(file_path)
    file_size = os.path.getsize(file_path)

    # 如果前端没传 text，从 text_tasks 查找
    if not text_content and text_index > 0:
        pkg_id = packet.get('package_id')
        if pkg_id:
            text_doc = db.text_tasks.find_one({
                'team_id': packet['team_id'],
                'package_id': pkg_id,
                'order': text_index
            })
            if text_doc:
                text_content = text_doc.get('text', '')

    now = datetime.now(timezone.utc)

    # 检查是否是重录 (覆盖已有的 text_index)
    existing_audio = db.audio_records.find_one({
        'packet_id': packet['_id'],
        'text_index': text_index
    })

    if existing_audio:
        # 重录逻辑：删除旧文件，更新记录，不增加 audio_count
        old_path = existing_audio.get('file_path')
        if old_path and os.path.exists(old_path):
            try:
                os.remove(old_path)
            except Exception as e:
                logger.warning(f"无法删除旧音频文件 {old_path}: {e}")
        
        db.audio_records.update_one(
            {'_id': existing_audio['_id']},
            {'$set': {
                'audio_id': audio_uuid,
                'filename': unique_name,
                'file_path': file_path,
                'file_size': file_size,
                'duration': duration,
                'text': text_content,
                'record_time': now,
                'audit_status': 'pending',
                'audit_comment': '',
                'updated_at': now
            }}
        )
        # 仅更新时间
        db.packets.update_one({'_id': packet['_id']}, {'$set': {'status': 'recording', 'updated_at': now}})
        logger.success('团队音频重录: packet={} | old_audio={} | new_audio={}', str(packet['_id']), str(existing_audio['_id']), audio_uuid)
        
        new_count = packet['audio_count']
    else:
        # 新增逻辑：检查是否已满，保存新记录
        if packet['audio_count'] >= packet_size:
            # 删掉刚刚保存的文件
            if os.path.exists(file_path):
                os.remove(file_path)
            return jsonify({'code': 400, 'message': f'该包已满 {packet_size} 条'}), 400

        audio_doc = {
            'audio_id': audio_uuid,
            'packet_id': packet['_id'],
            'team_id': packet['team_id'],
            'user_id': g.user_id,
            'openid': g.openid,
            'filename': unique_name,
            'file_path': file_path,
            'file_size': file_size,
            'duration': duration,
            'text': text_content,
            'text_index': text_index,
            'record_time': now,
            'audit_status': 'pending',
            'audit_comment': '',
            'audit_time': None,
            'created_at': now
        }
        db.audio_records.insert_one(audio_doc)

        # 更新 Packet 计数
        db.packets.update_one(
            {'_id': packet['_id']},
            {'$inc': {'audio_count': 1}, '$set': {'status': 'recording', 'updated_at': now}}
        )
        new_count = packet['audio_count'] + 1
        logger.success('团队音频上传: {}/{} | packet={} | audio_id={} | user_id={}',
                       new_count, packet_size, str(packet['_id']), audio_uuid, g.user_id)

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

    db = current_app.config['db']

    try:
        packet = db.packets.find_one({'_id': ObjectId(packet_id), 'user_id': g.user_id})
    except Exception:
        return jsonify({'code': 400, 'message': '无效的 packet_id'}), 400

    if not packet:
        return jsonify({'code': 404, 'message': '未找到录制包'}), 404

    if packet['status'] != 'recording':
        return jsonify({'code': 400, 'message': '该包状态不可提交'}), 400

    team = db.teams.find_one({'_id': packet['team_id']})
    packet_size = team.get('packet_size', 10) if team else 10

    if packet['audio_count'] < packet_size:
        return jsonify({
            'code': 400,
            'message': f'尚未录满 {packet_size} 条，当前 {packet["audio_count"]} 条'
        }), 400

    now = datetime.now(timezone.utc)
    db.packets.update_one(
        {'_id': packet['_id']},
        {'$set': {'status': 'submitted', 'submit_time': now, 'updated_at': now}}
    )

    logger.success('包已提交: packet_id={} | user_id={}', str(packet['_id']), g.user_id)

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
    db = current_app.config['db']
    page = int(request.args.get('page', 1))
    page_size = int(request.args.get('pageSize', 20))
    skip = (page - 1) * page_size

    query = {'user_id': g.user_id}
    total = db.audio_records.count_documents(query)
    cursor = db.audio_records.find(query) \
        .sort('record_time', -1) \
        .skip(skip) \
        .limit(page_size)

    # 预加载团队信息
    team_cache = {}

    items = []
    for a in cursor:
        team_id = a.get('team_id')
        if team_id and team_id not in team_cache:
            t = db.teams.find_one({'_id': team_id})
            team_cache[team_id] = t
        team = team_cache.get(team_id)

        items.append({
            '_id': str(a['_id']),
            'audio_id': a.get('audio_id', ''),
            'text': a.get('text', ''),
            'text_index': a.get('text_index', 0),
            'duration': a.get('duration', 0),
            'file_size': a.get('file_size', 0),
            'filename': a.get('filename', ''),
            'audit_status': a.get('audit_status', 'pending'),
            'audit_comment': a.get('audit_comment', ''),
            'team_name': team.get('team_name', '') if team else '',
            'dialect': team.get('dialect', '') if team else '',
            'record_time': a.get('record_time', '').isoformat() if a.get('record_time') else ''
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
    db = current_app.config['db']

    packets = list(db.packets.find({'user_id': g.user_id}).sort('created_at', -1))

    result = []
    for p in packets:
        team = db.teams.find_one({'_id': p['team_id']})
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
        '_id': str(team['_id']),
        'team_name': team.get('team_name', ''),
        'invite_code': team.get('invite_code', ''),
        'region': team.get('region', ''),
        'dialect': team.get('dialect', ''),
        'packet_size': team.get('packet_size', 10)
    }


def _serialize_packet(packet):
    if not packet:
        return None
    return {
        '_id': str(packet['_id']),
        'team_id': str(packet.get('team_id', '')),
        'packet_index': packet.get('packet_index', 0),
        'package_id': packet.get('package_id', ''),
        'status': packet.get('status', ''),
        'audio_count': packet.get('audio_count', 0),
        'submit_time': packet.get('submit_time', '').isoformat() if packet.get('submit_time') else None,
        'created_at': packet.get('created_at', '').isoformat() if packet.get('created_at') else None
    }


def _serialize_audio(audio):
    if not audio:
        return None
    return {
        '_id': str(audio['_id']),
        'audio_id': audio.get('audio_id', ''),
        'duration': audio.get('duration', 0),
        'text': audio.get('text', ''),
        'text_index': audio.get('text_index', 0),
        'audit_status': audio.get('audit_status', 'pending'),
        'audit_comment': audio.get('audit_comment', ''),
        'record_time': audio.get('record_time', '').isoformat() if audio.get('record_time') else None
    }
