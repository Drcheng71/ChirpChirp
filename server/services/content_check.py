# services/content_check.py — 内容安全检查服务

import requests
from config.settings import Config
from config.logger import logger


def get_access_token() -> str:
    """
    获取微信接口调用凭据 access_token
    注意：生产环境应缓存 access_token（有效期 2 小时）
    """
    url = (
        f'https://api.weixin.qq.com/cgi-bin/token'
        f'?grant_type=client_credential'
        f'&appid={Config.WECHAT_APPID}'
        f'&secret={Config.WECHAT_SECRET}'
    )
    try:
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if data.get('access_token'):
            logger.debug('access_token 获取成功')
        else:
            logger.warning('access_token 获取失败: {}', data)
        return data.get('access_token', '')
    except Exception as e:
        logger.error('获取 access_token 异常: {}', e)
        return ''


def check_audio_async(media_url: str, openid: str) -> dict:
    """
    调用微信 mediaCheckAsync 接口对音频进行异步内容安全审核

    注意：
    - 此接口需要小程序正式上线后才能调用
    - 开发阶段此函数返回模拟的通过结果

    :param media_url: 音频文件的可访问 URL
    :param openid: 用户 openid
    :return: {'pass': True/False, 'trace_id': '...'}
    """
    # ===== 开发阶段打桩 =====
    if Config.WECHAT_APPID == 'YOUR_APPID':
        logger.debug('开发模式：跳过内容安全检查')
        return {'pass': True, 'trace_id': 'dev-mode-skip'}

    # ===== 生产环境调用 =====
    try:
        access_token = get_access_token()
        if not access_token:
            logger.error('获取 access_token 失败，跳过内容安全检查')
            return {'pass': True, 'trace_id': 'token-error'}

        url = f'https://api.weixin.qq.com/wxa/media_check_async?access_token={access_token}'
        payload = {
            'media_url': media_url,
            'media_type': 1,  # 1=音频
            'version': 2,
            'openid': openid,
            'scene': 1  # 1=资料
        }
        logger.info('发起内容安全检查: media_url={}, openid={}...', media_url, openid[:8])
        resp = requests.post(url, json=payload, timeout=15)
        result = resp.json()

        if result.get('errcode') == 0:
            logger.info('内容安全检查已提交: trace_id={}', result.get('trace_id', ''))
            return {
                'pass': True,  # 异步结果需要通过回调获取
                'trace_id': result.get('trace_id', '')
            }
        else:
            logger.error('内容安全检查接口错误: errcode={}, errmsg={}',
                         result.get('errcode'), result.get('errmsg'))
            return {
                'pass': True,  # 降级处理：审核失败时不阻断上传
                'trace_id': f"error-{result.get('errcode')}"
            }
    except Exception as e:
        logger.error('内容安全检查异常: {}', e)
        return {'pass': True, 'trace_id': 'exception'}
