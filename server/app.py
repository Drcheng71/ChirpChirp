# app.py — Flask 应用入口

import os
import time

from flask import Flask, request as flask_request
from flask_cors import CORS

from config.settings import Config
from config.logger import logger
from models import db


def create_app():
    """Flask 应用工厂"""
    app = Flask(__name__)

    # ========== 基础配置 ==========
    app.config['MAX_CONTENT_LENGTH'] = Config.MAX_CONTENT_LENGTH
    app.config['SQLALCHEMY_DATABASE_URI'] = Config.MYSQL_URI
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_recycle': 3600,
        'pool_pre_ping': True,
        'pool_size': 10,
        'max_overflow': 20
    }

    # ========== CORS ==========
    CORS(app, resources={r'/api/*': {'origins': '*'}})

    # ========== MySQL 连接 (SQLAlchemy) ==========
    db.init_app(app)

    with app.app_context():
        try:
            db.create_all()
            logger.success('MySQL 已连接，表已创建: {}', Config.MYSQL_URI.split('@')[-1] if '@' in Config.MYSQL_URI else Config.MYSQL_URI)
        except Exception as e:
            logger.warning('MySQL 表创建失败（服务器仍将启动）: {}', e)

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
    from routes.auth import auth_bp
    from routes.audio import audio_bp
    from routes.team import team_bp
    from routes.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(audio_bp)
    app.register_blueprint(team_bp)
    app.register_blueprint(admin_bp)

    # ========== 静态文件托管 (上传的音频) ==========
    upload_dir = Config.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)

    @app.route('/uploads/<path:filename>')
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
    logger.info('  数据库: MySQL')
    logger.info('============================================')
    application.run(
        host=Config.HOST,
        port=Config.PORT,
        debug=Config.DEBUG
    )
