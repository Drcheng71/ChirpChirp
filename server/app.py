# app.py — Flask 应用入口

import os
import time

from flask import Flask, request as flask_request
from flask_cors import CORS
from pymongo import MongoClient

from config.settings import Config
from config.logger import logger
from routes.auth import auth_bp
from routes.audio import audio_bp
from routes.team import team_bp
from routes.admin import admin_bp


def create_app():
    """Flask 应用工厂"""
    app = Flask(__name__)

    # ========== 基础配置 ==========
    app.config['MAX_CONTENT_LENGTH'] = Config.MAX_CONTENT_LENGTH

    # ========== CORS ==========
    CORS(app, resources={r'/api/*': {'origins': '*'}})

    # ========== MongoDB 连接 ==========
    client = MongoClient(Config.MONGODB_URI)
    db = client[Config.MONGODB_DB]
    app.config['db'] = db

    # 创建索引（延迟容错：MongoDB 暂不可用时不阻断启动）
    try:
        db.users.create_index('openid', unique=True)
        db.audios.create_index([('openid', 1), ('created_at', -1)])
        # 团队任务模块索引
        db.teams.create_index('invite_code', unique=True)
        db.packets.create_index([('team_id', 1), ('user_id', 1), ('status', 1)])
        db.audio_records.create_index([('packet_id', 1), ('created_at', 1)])
        db.audio_records.create_index([('team_id', 1), ('audit_status', 1), ('created_at', -1)])
        db.audio_records.create_index('audio_id', unique=True)
        db.text_tasks.create_index([('team_id', 1), ('package_id', 1), ('order', 1)])
        db.blacklist.create_index([('team_id', 1), ('user_id', 1)], unique=True)
        logger.success('MongoDB 已连接: {}/{}', Config.MONGODB_URI, Config.MONGODB_DB)
    except Exception as e:
        logger.warning('MongoDB 索引创建失败（服务器仍将启动）: {}', e)

    # ========== 请求日志中间件 ==========
    @app.before_request
    def log_request_start():
        flask_request._start_time = time.time()
        logger.info(
            '→ {} {} | IP: {} | UA: {}',
            flask_request.method,
            flask_request.path,
            flask_request.remote_addr,
            flask_request.headers.get('User-Agent', '-')[:80],
        )

    @app.after_request
    def log_request_end(response):
        elapsed = (time.time() - getattr(flask_request, '_start_time', time.time())) * 1000
        log_fn = logger.info if response.status_code < 400 else logger.warning
        log_fn(
            '← {} {} | {} | {:.1f}ms',
            flask_request.method,
            flask_request.path,
            response.status_code,
            elapsed,
        )
        return response

    # ========== 注册路由 ==========
    app.register_blueprint(auth_bp)
    app.register_blueprint(audio_bp)
    app.register_blueprint(team_bp)
    app.register_blueprint(admin_bp)

    # ========== 静态文件托管 (上传的音频) ==========
    upload_dir = Config.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)

    @app.route('/uploads/<filename>')
    def uploaded_file(filename):
        from flask import send_from_directory
        return send_from_directory(upload_dir, filename)

    # ========== 健康检查 ==========
    @app.route('/health')
    def health():
        return {'status': 'ok', 'service': 'audio-collector'}

    # ========== 全局错误处理 ==========
    @app.errorhandler(404)
    def not_found(e):
        logger.warning('404 接口不存在: {} {}', flask_request.method, flask_request.path)
        return {'code': 404, 'message': '接口不存在'}, 404

    @app.errorhandler(413)
    def too_large(e):
        logger.warning('413 文件过大: {} {}', flask_request.method, flask_request.path)
        return {'code': 413, 'message': '文件过大，最大支持 50MB'}, 413

    @app.errorhandler(500)
    def server_error(e):
        logger.error('500 服务器内部错误: {} {} | {}', flask_request.method, flask_request.path, e)
        return {'code': 500, 'message': '服务器内部错误'}, 500

    return app


if __name__ == '__main__':
    application = create_app()
    logger.info('============================================')
    logger.info('  音频采集服务启动')
    logger.info('  地址: http://{}:{}', Config.HOST, Config.PORT)
    logger.info('  调试模式: {}', Config.DEBUG)
    logger.info('  上传目录: {}', Config.UPLOAD_DIR)
    logger.info('============================================')
    application.run(
        host=Config.HOST,
        port=Config.PORT,
        debug=Config.DEBUG
    )
