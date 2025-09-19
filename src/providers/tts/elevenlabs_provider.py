"""
ElevenLabs TTS 提供商实现

使用 ElevenLabs API 提供高质量语音合成服务。
"""

import asyncio
import os
import tempfile
import json
from typing import Dict, List, Any, Optional
from datetime import datetime
import hashlib

try:
    import aiohttp
except ImportError:
    aiohttp = None

from src.providers.tts.base_provider import BaseTTSProvider
from src.interfaces.tts_provider import (
    VoiceConfig,
    AudioSettings,
    AudioResult,
    TTSProviderError,
    APIError,
    RateLimitError,
    ConfigurationError
)
from src.config.logging import worker_logger


class ElevenLabsProvider(BaseTTSProvider):
    """ElevenLabs TTS 提供商实现"""

    def __init__(self, **config):
        super().__init__(**config)
        self.provider_name = "elevenlabs"

        if aiohttp is None:
            raise ConfigurationError(
                "aiohttp library not installed. Please install with: pip install aiohttp",
                self.provider_name
            )

        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url', 'https://api.elevenlabs.io/v1')
        self.model_id = config.get('model', 'eleven_monolingual_v1')

        if not self.api_key:
            raise ConfigurationError(
                "ElevenLabs API key is required",
                self.provider_name
            )

        # 缓存的声音列表
        self._voice_cache = None
        self._cache_timestamp = None
        self._cache_duration = 3600  # 缓存1小时

        # 支持的音频格式
        self.supported_formats = ['mp3', 'wav', 'ogg', 'flac']

        # 模型定价（每1000字符的价格，美元）
        self.pricing = {
            'eleven_monolingual_v1': 0.30,
            'eleven_multilingual_v1': 0.30,
            'eleven_multilingual_v2': 0.30,
            'eleven_turbo_v2': 0.20
        }

    async def get_supported_voices(self) -> List[VoiceConfig]:
        """获取支持的声音配置"""
        # 检查缓存
        now = datetime.now()
        if (self._voice_cache and self._cache_timestamp and
            (now.timestamp() - self._cache_timestamp) < self._cache_duration):
            return self._voice_cache

        try:
            voices = await self._fetch_voices_from_api()
            self._voice_cache = voices
            self._cache_timestamp = now.timestamp()
            return voices
        except Exception as e:
            worker_logger.warning(
                f"获取 ElevenLabs 声音列表失败，使用默认配置: {e}",
                extra={"provider": self.provider_name}
            )
            return self._get_default_voices()

    def get_supported_formats(self) -> List[str]:
        """获取支持的音频格式"""
        return self.supported_formats.copy()

    async def synthesize_speech(
        self,
        text: str,
        voice_config: VoiceConfig,
        audio_settings: AudioSettings
    ) -> AudioResult:
        """合成语音"""
        try:
            # 预处理文本
            text = self._sanitize_text(text)
            if not text:
                raise TTSProviderError("文本内容为空", self.provider_name)

            # 验证配置
            if not self._validate_voice_config(voice_config):
                raise ConfigurationError(
                    f"不支持的声音配置: {voice_config.voice_id}",
                    self.provider_name
                )

            if not self._validate_audio_settings(audio_settings):
                raise ConfigurationError(
                    f"不支持的音频设置: {audio_settings.format}",
                    self.provider_name
                )

            # 估算成本
            estimated_cost = self._estimate_cost(text)

            worker_logger.info(
                f"开始 ElevenLabs TTS 语音合成",
                extra={
                    "provider": self.provider_name,
                    "text_length": len(text),
                    "voice": voice_config.voice_id,
                    "model": self.model_id,
                    "estimated_cost": estimated_cost
                }
            )

            # 准备请求数据
            request_data = {
                "text": text,
                "model_id": self.model_id,
                "voice_settings": {
                    "stability": voice_config.provider_specific.get('stability', 0.5),
                    "similarity_boost": voice_config.provider_specific.get('similarity_boost', 0.5),
                    "style": voice_config.provider_specific.get('style', 0.0),
                    "use_speaker_boost": voice_config.provider_specific.get('use_speaker_boost', True)
                }
            }

            # 调用 API
            audio_data = await self._make_api_call(voice_config.voice_id, request_data)

            # 保存音频文件
            audio_file = await self._save_audio_data(audio_data, audio_settings.format)

            # 获取音频信息
            duration = await self._get_audio_duration(audio_file)
            file_size = os.path.getsize(audio_file)

            # 计算实际成本
            actual_cost = self._calculate_actual_cost(len(text))
            self._track_request(actual_cost, len(text), duration)

            audio_result = AudioResult(
                audio_file_path=audio_file,
                duration_seconds=duration,
                file_size_bytes=file_size,
                format=audio_settings.format,
                sample_rate=audio_settings.sample_rate or 22050,
                channels=1,
                text_length=len(text),
                voice_used=voice_config.voice_id,
                provider_cost=actual_cost,
                metadata={
                    'model': self.model_id,
                    'provider': self.provider_name,
                    'voice_settings': request_data['voice_settings'],
                    'generated_at': datetime.now().isoformat(),
                    'text_hash': hashlib.md5(text.encode()).hexdigest()
                }
            )

            worker_logger.info(
                f"ElevenLabs TTS 语音合成完成",
                extra={
                    "provider": self.provider_name,
                    "duration": duration,
                    "file_size": file_size,
                    "cost": actual_cost
                }
            )

            return audio_result

        except Exception as e:
            self._handle_api_error(e)

    async def synthesize_batch(
        self,
        texts: List[str],
        voice_config: VoiceConfig,
        audio_settings: AudioSettings
    ) -> List[AudioResult]:
        """批量合成语音"""
        try:
            worker_logger.info(
                f"开始批量 ElevenLabs TTS 语音合成",
                extra={
                    "provider": self.provider_name,
                    "batch_size": len(texts)
                }
            )

            # 控制并发数量，ElevenLabs 有速率限制
            semaphore = asyncio.Semaphore(3)

            async def synthesize_single(text: str) -> AudioResult:
                async with semaphore:
                    # 添加延迟以避免速率限制
                    await asyncio.sleep(0.5)
                    return await self.synthesize_speech(text, voice_config, audio_settings)

            # 执行批量合成
            tasks = [synthesize_single(text) for text in texts]
            results = await asyncio.gather(*tasks)

            worker_logger.info(
                f"批量 ElevenLabs TTS 语音合成完成",
                extra={
                    "provider": self.provider_name,
                    "completed": len(results),
                    "total": len(texts)
                }
            )

            return results

        except Exception as e:
            worker_logger.error(
                f"批量 ElevenLabs TTS 语音合成失败: {e}",
                extra={"provider": self.provider_name}
            )
            raise

    async def combine_audio_files(
        self,
        audio_files: List[str],
        output_settings: AudioSettings,
        silence_duration: float = 1.0
    ) -> AudioResult:
        """合并音频文件"""
        # 使用基类的实现
        return await super().combine_audio_files(audio_files, output_settings, silence_duration)

    async def _fetch_voices_from_api(self) -> List[VoiceConfig]:
        """从 API 获取声音列表"""
        url = f"{self.base_url}/voices"
        headers = {
            "Accept": "application/json",
            "xi-api-key": self.api_key
        }

        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers) as response:
                if response.status != 200:
                    raise APIError(
                        f"获取声音列表失败: {response.status}",
                        self.provider_name
                    )

                data = await response.json()
                voices = []

                for voice_data in data.get('voices', []):
                    voice = VoiceConfig(
                        voice_id=voice_data['voice_id'],
                        name=voice_data['name'],
                        gender=self._detect_gender(voice_data.get('labels', {})),
                        language=self._detect_language(voice_data.get('labels', {})),
                        description=voice_data.get('description', ''),
                        sample_rate=22050,  # ElevenLabs 默认采样率
                        provider_specific={
                            'category': voice_data.get('category'),
                            'labels': voice_data.get('labels', {}),
                            'preview_url': voice_data.get('preview_url'),
                            'stability': 0.5,
                            'similarity_boost': 0.5,
                            'style': 0.0,
                            'use_speaker_boost': True
                        }
                    )
                    voices.append(voice)

                return voices

    def _get_default_voices(self) -> List[VoiceConfig]:
        """获取默认声音配置"""
        return [
            VoiceConfig(
                voice_id="pNInz6obpgDQGcFmaJgB",  # Adam
                name="Adam",
                gender="male",
                language="en",
                description="Deep male voice",
                sample_rate=22050,
                provider_specific={
                    'stability': 0.5,
                    'similarity_boost': 0.5,
                    'style': 0.0,
                    'use_speaker_boost': True
                }
            ),
            VoiceConfig(
                voice_id="EXAVITQu4vr4xnSDxMaL",  # Bella
                name="Bella",
                gender="female",
                language="en",
                description="Clear female voice",
                sample_rate=22050,
                provider_specific={
                    'stability': 0.5,
                    'similarity_boost': 0.5,
                    'style': 0.0,
                    'use_speaker_boost': True
                }
            )
        ]

    def _detect_gender(self, labels: Dict[str, Any]) -> str:
        """从标签中检测性别"""
        if isinstance(labels, dict):
            # 检查常见的性别标签
            for key, value in labels.items():
                if 'gender' in key.lower():
                    if isinstance(value, str):
                        return value.lower()
                if key.lower() in ['male', 'female']:
                    return key.lower()
                if isinstance(value, str) and value.lower() in ['male', 'female']:
                    return value.lower()

        return 'neutral'

    def _detect_language(self, labels: Dict[str, Any]) -> str:
        """从标签中检测语言"""
        if isinstance(labels, dict):
            # 检查常见的语言标签
            for key, value in labels.items():
                if 'language' in key.lower() or 'lang' in key.lower():
                    if isinstance(value, str):
                        return value.lower()
                if key.lower() in ['english', 'en']:
                    return 'en'

        return 'en'  # 默认英语

    async def _make_api_call(self, voice_id: str, request_data: Dict[str, Any]) -> bytes:
        """调用 ElevenLabs API"""
        url = f"{self.base_url}/text-to-speech/{voice_id}"
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": self.api_key
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=request_data) as response:
                if response.status == 200:
                    return await response.read()
                else:
                    error_text = await response.text()
                    raise APIError(
                        f"ElevenLabs API 调用失败: {response.status}, {error_text}",
                        self.provider_name
                    )

    async def _save_audio_data(self, audio_data: bytes, format: str) -> str:
        """保存音频数据到文件"""
        return self._create_temp_audio_file(format, audio_data)

    async def _get_audio_duration(self, file_path: str) -> float:
        """获取音频文件时长"""
        try:
            # 简单估算：基于文件大小
            file_size = os.path.getsize(file_path)
            # MP3 文件大约 1MB = 480秒（32kbps，ElevenLabs 质量）
            estimated_duration = file_size / (32 * 1024 / 8) * 60
            return max(1.0, estimated_duration)
        except Exception as e:
            worker_logger.warning(f"无法获取音频时长: {e}")
            return 10.0

    def _estimate_cost(self, text: str) -> float:
        """估算语音合成成本"""
        char_count = len(text)
        cost_per_1k_chars = self.pricing.get(self.model_id, 0.30)
        return (char_count / 1000) * cost_per_1k_chars

    def _calculate_actual_cost(self, text_length: int) -> float:
        """计算实际成本"""
        return self._estimate_cost("x" * text_length)

    def _handle_api_error(self, e: Exception) -> None:
        """处理API错误"""
        error_message = str(e)

        # 检查是否是速率限制错误
        if 'rate limit' in error_message.lower() or '429' in error_message:
            retry_after = self._extract_retry_after(error_message)
            raise RateLimitError(
                f"ElevenLabs API速率限制: {error_message}",
                self.provider_name,
                retry_after or 60  # 默认60秒
            )

        # 检查是否是配置错误
        if 'unauthorized' in error_message.lower() or '401' in error_message:
            raise ConfigurationError(
                f"ElevenLabs API配置错误: {error_message}",
                self.provider_name
            )

        # 检查是否是配额错误
        if 'quota' in error_message.lower() or 'limit' in error_message.lower():
            raise ConfigurationError(
                f"ElevenLabs API配额不足: {error_message}",
                self.provider_name
            )

        # 其他API错误
        raise APIError(
            f"ElevenLabs API调用失败: {error_message}",
            self.provider_name
        )

    async def check_health(self) -> bool:
        """检查提供商健康状态"""
        try:
            # 获取声音列表作为健康检查
            voices = await self.get_supported_voices()
            return len(voices) > 0
        except Exception as e:
            worker_logger.error(
                f"ElevenLabs 健康检查失败: {e}",
                extra={"provider": self.provider_name}
            )
            return False