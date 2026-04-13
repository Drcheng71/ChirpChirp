# models.py — SQLAlchemy 数据模型

from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    """用户表"""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    openid = db.Column(db.String(64), unique=True, nullable=False, index=True)
    session_key = db.Column(db.String(128), default='')
    nickname = db.Column(db.String(128), default='')
    phone = db.Column(db.String(32), default='')
    gender = db.Column(db.String(16), default='')
    area = db.Column(db.String(128), default='')
    avatar_url = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    last_login_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            'id': self.id,
            'openid': self.openid,
            'nickname': self.nickname,
            'phone': self.phone,
            'gender': self.gender,
            'area': self.area,
            'avatar_url': self.avatar_url,
            'created_at': self.created_at.isoformat() if self.created_at else '',
            'last_login_at': self.last_login_at.isoformat() if self.last_login_at else ''
        }


class Team(db.Model):
    """团队表"""
    __tablename__ = 'teams'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    team_name = db.Column(db.String(128), nullable=False)
    invite_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    region = db.Column(db.String(128), default='')
    dialect = db.Column(db.String(128), default='')
    packet_size = db.Column(db.Integer, default=10)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            '_id': str(self.id),
            'team_name': self.team_name,
            'invite_code': self.invite_code,
            'region': self.region,
            'dialect': self.dialect,
            'packet_size': self.packet_size,
            'created_at': self.created_at.isoformat() if self.created_at else ''
        }


class Packet(db.Model):
    """录制包表"""
    __tablename__ = 'packets'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    openid = db.Column(db.String(64), default='')
    packet_index = db.Column(db.Integer, default=1)
    package_id = db.Column(db.String(64), nullable=True, index=True)
    status = db.Column(db.String(32), default='recording', index=True)  # recording / submitted / approved / rejected
    audio_count = db.Column(db.Integer, default=0)
    submit_time = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    team = db.relationship('Team', backref=db.backref('packets', lazy='dynamic'))
    user = db.relationship('User', backref=db.backref('packets', lazy='dynamic'))

    def to_dict(self):
        return {
            '_id': str(self.id),
            'team_id': str(self.team_id),
            'user_id': str(self.user_id),
            'packet_index': self.packet_index,
            'package_id': self.package_id or '',
            'status': self.status,
            'audio_count': self.audio_count,
            'submit_time': self.submit_time.isoformat() if self.submit_time else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class TextTask(db.Model):
    """文本任务表"""
    __tablename__ = 'text_tasks'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=False, index=True)
    package_id = db.Column(db.String(64), nullable=False, index=True)
    text = db.Column(db.Text, nullable=False)
    order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    team = db.relationship('Team', backref=db.backref('text_tasks', lazy='dynamic'))


class AudioRecord(db.Model):
    """团队音频记录表"""
    __tablename__ = 'audio_records'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    audio_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    packet_id = db.Column(db.Integer, db.ForeignKey('packets.id'), nullable=False, index=True)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    openid = db.Column(db.String(64), default='')
    filename = db.Column(db.String(256), default='')
    file_path = db.Column(db.String(512), default='')
    file_size = db.Column(db.Integer, default=0)
    duration = db.Column(db.Integer, default=0)  # 毫秒
    text = db.Column(db.Text, default='')
    text_index = db.Column(db.Integer, default=0)
    clip_start = db.Column(db.String(16), default='')  # 格式: XX.XX.XX (分.秒.百分秒)
    clip_end = db.Column(db.String(16), default='')    # 格式: XX.XX.XX (分.秒.百分秒)
    record_time = db.Column(db.DateTime, nullable=True)
    audit_status = db.Column(db.String(32), default='pending', index=True)  # pending / pass / rejected / re_record
    audit_comment = db.Column(db.Text, default='')
    audit_time = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    packet = db.relationship('Packet', backref=db.backref('audio_records', lazy='dynamic'))
    team = db.relationship('Team', backref=db.backref('audio_records', lazy='dynamic'))
    user = db.relationship('User', backref=db.backref('audio_records', lazy='dynamic'))

    def to_dict(self):
        return {
            '_id': str(self.id),
            'audio_id': self.audio_id,
            'duration': self.duration,
            'text': self.text,
            'text_index': self.text_index,
            'clip_start': self.clip_start,
            'clip_end': self.clip_end,
            'audit_status': self.audit_status,
            'audit_comment': self.audit_comment,
            'record_time': self.record_time.isoformat() if self.record_time else None
        }


class Audio(db.Model):
    """独立上传音频表"""
    __tablename__ = 'audios'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    openid = db.Column(db.String(64), nullable=False, index=True)
    filename = db.Column(db.String(256), default='')
    original_name = db.Column(db.String(256), default='')
    file_path = db.Column(db.String(512), default='')
    file_size = db.Column(db.Integer, default=0)
    duration = db.Column(db.Integer, default=0)
    format = db.Column(db.String(16), default='')
    sample_rate = db.Column(db.Integer, default=0)
    clip_start = db.Column(db.String(16), default='')  # 格式: XX.XX.XX
    clip_end = db.Column(db.String(16), default='')    # 格式: XX.XX.XX
    status = db.Column(db.String(32), default='pending')
    content_check_id = db.Column(db.String(128), default='')
    tags = db.Column(db.Text, default='[]')  # JSON 字符串
    metadata_json = db.Column(db.Text, default='{}')  # JSON 字符串
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship('User', backref=db.backref('audios', lazy='dynamic'))


class Blacklist(db.Model):
    """黑名单表"""
    __tablename__ = 'blacklist'

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    reason = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    created_by = db.Column(db.String(64), default='')

    team = db.relationship('Team', backref=db.backref('blacklist_entries', lazy='dynamic'))
    user = db.relationship('User', backref=db.backref('blacklist_entries', lazy='dynamic'))

    __table_args__ = (
        db.UniqueConstraint('team_id', 'user_id', name='uq_blacklist_team_user'),
    )
