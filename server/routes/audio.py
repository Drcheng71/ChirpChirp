# routes/audio.py — 音频上传与管理路由

import os
import uuid
from datetime import datetime, timezone

from flask import Blueprint, request, jsonify, g, current_app
from bson import ObjectId

from middleware.auth import login_required
from services.content_check import check_audio_async
from config.settings import Config
from config.logger import logger

audio_bp = Blueprint('audio', __name__, url_prefix='/api/audio')


def allowed_file(filename: str) -> bool:
    """检查文件扩展名是否允许"""
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in Config.ALLOWED_EXTENSIONS


@audio_bp.route('/upload', methods=['POST'])
@login_required
def upload():
    """
    上传音频文件

    FormData:
        file: 音频文件
        duration: 录音时长 (ms)
        format: 音频格式
        sampleRate: 采样率

    Response:
        { "code": 200, "audio_id": "...", "filename": "..." }
    """
    if 'file' not in request.files:
        logger.warning('上传请求缺少音频文件 | openid={}', g.openid[:8])
        return jsonify({'code': 400, 'message': '缺少音频文件'}), 400

    file = request.files['file']
    if file.filename == '':
        logger.warning('上传文件名为空 | openid={}', g.openid[:8])
        return jsonify({'code': 400, 'message': '文件名为空'}), 400

    # 生成唯一文件名
    original_name = file.filename
    ext = original_name.rsplit('.', 1)[1].lower() if '.' in original_name else 'mp3'
    if ext not in Config.ALLOWED_EXTENSIONS:
        logger.warning('不支持的文件扩展名: {}, 使用默认 mp3 | openid={}', ext, g.openid[:8])
        ext = 'mp3'  # 默认扩展名
    unique_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"

    # 确保上传目录存在
    upload_dir = Config.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)

    # 保存文件
    file_path = os.path.join(upload_dir, unique_name)
    file.save(file_path)

    # 获取文件大小
    file_size = os.path.getsize(file_path)

    # 解析表单元数据
    duration = int(request.form.get('duration', 0))
    audio_format = request.form.get('format', ext)
    sample_rate = int(request.form.get('sampleRate', 16000))

    logger.info(
        '音频文件已保存: {} | 大小: {} bytes | 时长: {}ms | 格式: {} | 采样率: {} | openid={}',
        unique_name, file_size, duration, audio_format, sample_rate, g.openid[:8]
    )

    # 内容安全检查（异步）
    # 生产环境需要提供可公网访问的 URL
    check_result = check_audio_async(
        media_url=f'http://localhost:{Config.PORT}/uploads/{unique_name}',
        openid=g.openid
    )

    # 写入 MongoDB
    db = current_app.config['db']
    now = datetime.now(timezone.utc)
    doc = {
        'user_id': g.user_id,
        'openid': g.openid,
        'filename': unique_name,
        'original_name': original_name,
        'file_path': file_path,
        'file_size': file_size,
        'duration': duration,
        'format': audio_format,
        'sample_rate': sample_rate,
        'status': 'pending',  # pending → approved / rejected
        'content_check_id': check_result.get('trace_id', ''),
        'tags': [],
        'metadata': {},
        'created_at': now,
        'updated_at': now
    }
    result = db.audios.insert_one(doc)

    logger.success(
        '文件上传成功: {} | audio_id={} | {} bytes | {}ms | openid={}',
        unique_name, str(result.inserted_id), file_size, duration, g.openid[:8]
    )
    return jsonify({
        'code': 200,
        'message': '上传成功',
        'audio_id': str(result.inserted_id),
        'filename': unique_name
    }), 200


@audio_bp.route('/list', methods=['GET'])
@login_required
def list_audios():
    """
    获取当前用户的录音列表（分页）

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

    # 查询条件
    query = {'openid': g.openid}

    total = db.audios.count_documents(query)
    cursor = db.audios.find(query) \
        .sort('created_at', -1) \
        .skip(skip) \
        .limit(page_size)

    items = []
    for doc in cursor:
        items.append({
            '_id': str(doc['_id']),
            'filename': doc.get('filename', ''),
            'originalName': doc.get('original_name', ''),
            'fileSize': doc.get('file_size', 0),
            'duration': doc.get('duration', 0),
            'format': doc.get('format', ''),
            'sampleRate': doc.get('sample_rate', 0),
            'status': doc.get('status', 'pending'),
            'tags': doc.get('tags', []),
            'createdAt': doc.get('created_at', '').isoformat() if doc.get('created_at') else '',
        })

    logger.info(
        '查询录音列表: page={}, pageSize={}, total={}, 返回 {} 条 | openid={}',
        page, page_size, total, len(items), g.openid[:8]
    )

    return jsonify({
        'code': 200,
        'list': items,
        'total': total,
        'page': page,
        'pageSize': page_size
    })


@audio_bp.route('/<audio_id>', methods=['DELETE'])
@login_required
def delete_audio(audio_id):
    """
    删除一条录音

    Path Params:
        audio_id: MongoDB 文档 _id

    Response:
        { "code": 200, "message": "删除成功" }
    """
    db = current_app.config['db']

    try:
        obj_id = ObjectId(audio_id)
    except Exception:
        logger.warning('无效的 audio_id: {} | openid={}', audio_id, g.openid[:8])
        return jsonify({'code': 400, 'message': '无效的 audio_id'}), 400

    doc = db.audios.find_one({'_id': obj_id, 'openid': g.openid})
    if not doc:
        logger.warning('录音不存在: audio_id={} | openid={}', audio_id, g.openid[:8])
        return jsonify({'code': 404, 'message': '录音不存在'}), 404

    # 删除物理文件
    file_path = doc.get('file_path', '')
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
            logger.info('已删除物理文件: {}', file_path)
        except Exception as e:
            logger.error('删除文件失败: {} | 错误: {}', file_path, e)

    # 删除数据库记录
    db.audios.delete_one({'_id': obj_id})

    logger.success('录音删除成功: audio_id={} | 文件={} | openid={}',
                   audio_id, doc.get('filename', ''), g.openid[:8])
    return jsonify({'code': 200, 'message': '删除成功'})
