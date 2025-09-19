"""
OpenAI TTS 提供商实现

使用 OpenAI Text-to-Speech API 提供语音合成服务。
"""

import asyncio
import os
import tempfile
from typing import Dict, List, Any, Optional
from datetime import datetime
import hashlib

try:
    from openai import AsyncOpenAI
except ImportError:
    AsyncOpenAI = None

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


class OpenAITTSProvider(BaseTTSProvider):
    """OpenAI TTS 提供商实现"""

    def __init__(self, **config):
        super().__init__(**config)
        self.provider_name = "openai_tts"

        if AsyncOpenAI is None:
            raise ConfigurationError(
                "OpenAI library not installed. Please install with: pip install openai",
                self.provider_name
            )

        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url')
        self.model = config.get('model', 'tts-1')

        if not self.api_key:
            raise ConfigurationError(
                "OpenAI API key is required",
                self.provider_name
            )

        # 初始化客户端
        client_kwargs = {'api_key': self.api_key}
        if self.base_url:
            client_kwargs['base_url'] = self.base_url

        self.client = AsyncOpenAI(**client_kwargs)

        # 支持的声音配置
        self.supported_voices = {
            'alloy': {'gender': 'neutral', 'language': 'en', 'description': '中性声音'},
            'echo': {'gender': 'male', 'language': 'en', 'description': '男性声音'},
            'fable': {'gender': 'female', 'language': 'en', 'description': '女性声音'},
            'onyx': {'gender': 'male', 'language': 'en', 'description': '男性深沉声音'},
            'nova': {'gender': 'female', 'language': 'en', 'description': '女性清亮声音'},
            'shimmer': {'gender': 'female', 'language': 'en', 'description': '女性温和声音'}
        }

        # 支持的音频格式
        self.supported_formats = ['mp3', 'opus', 'aac', 'flac']

        # 模型定价（每1000字符的价格，美元）
        self.pricing = {
            'tts-1': 0.015,
            'tts-1-hd': 0.030
        }

    def get_supported_voices(self) -> List[VoiceConfig]:
        """获取支持的声音配置"""
        voices = []
        for voice_id, details in self.supported_voices.items():
            voice = VoiceConfig(
                voice_id=voice_id,
                name=voice_id.title(),
                gender=details['gender'],
                language=details['language'],
                description=details['description'],
                sample_rate=24000,  # OpenAI TTS 默认采样率
                provider_specific={'model': self.model}
            )
            voices.append(voice)
        return voices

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
            # 验证配置
            if voice_config.voice_id not in self.supported_voices:
                raise ConfigurationError(
                    f"不支持的声音: {voice_config.voice_id}",
                    self.provider_name
                )

            if audio_settings.format not in self.supported_formats:
                raise ConfigurationError(
                    f"不支持的音频格式: {audio_settings.format}",
                    self.provider_name
                )

            # 估算成本
            estimated_cost = self._estimate_cost(text)

            worker_logger.info(
                f"开始 OpenAI TTS 语音合成",
                extra={
                    "provider": self.provider_name,
                    "text_length": len(text),
                    "voice": voice_config.voice_id,
                    "format": audio_settings.format,
                    "estimated_cost": estimated_cost
                }
            )

            # 调用 OpenAI TTS API
            response = await self.client.audio.speech.create(
                model=self.model,
                voice=voice_config.voice_id,
                input=text,
                response_format=audio_settings.format,
                speed=audio_settings.speed
            )

            # 保存音频数据到临时文件
            audio_data = response.content
            temp_file = await self._save_audio_data(audio_data, audio_settings.format)

            # 获取音频信息
            duration = await self._get_audio_duration(temp_file)
            file_size = os.path.getsize(temp_file)

            # 跟踪请求和成本
            actual_cost = self._calculate_actual_cost(len(text))
            self._track_request(actual_cost)

            audio_result = AudioResult(
                audio_file_path=temp_file,
                duration_seconds=duration,
                file_size_bytes=file_size,
                format=audio_settings.format,
                sample_rate=audio_settings.sample_rate or 24000,
                channels=1,  # OpenAI TTS 输出单声道
                text_length=len(text),
                voice_used=voice_config.voice_id,
                provider_cost=actual_cost,
                metadata={
                    'model': self.model,
                    'provider': self.provider_name,
                    'generated_at': datetime.now().isoformat(),
                    'text_hash': hashlib.md5(text.encode()).hexdigest()
                }
            )

            worker_logger.info(
                f"OpenAI TTS 语音合成完成",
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
                f"开始批量 OpenAI TTS 语音合成",
                extra={
                    "provider": self.provider_name,
                    "batch_size": len(texts)
                }
            )

            # 并行处理，但控制并发数量
            semaphore = asyncio.Semaphore(5)  # 限制并发数为5

            async def synthesize_single(text: str) -> AudioResult:
                async with semaphore:
                    return await self.synthesize_speech(text, voice_config, audio_settings)

            # 执行批量合成
            tasks = [synthesize_single(text) for text in texts]
            results = await asyncio.gather(*tasks)

            worker_logger.info(
                f"批量 OpenAI TTS 语音合成完成",
                extra={
                    "provider": self.provider_name,
                    "completed": len(results),
                    "total": len(texts)
                }
            )

            return results

        except Exception as e:
            worker_logger.error(
                f"批量 OpenAI TTS 语音合成失败: {e}",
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
        try:
            # 使用 ffmpeg 或 pydub 合并音频文件
            # 这里提供一个基础实现，实际项目中可能需要更复杂的音频处理

            worker_logger.info(
                f"开始合并音频文件",
                extra={
                    "provider": self.provider_name,
                    "file_count": len(audio_files),
                    "silence_duration": silence_duration
                }
            )

            if not audio_files:
                raise TTSProviderError("没有音频文件可合并", self.provider_name)

            # 如果只有一个文件，直接返回
            if len(audio_files) == 1:
                file_path = audio_files[0]
                duration = await self._get_audio_duration(file_path)
                file_size = os.path.getsize(file_path)

                return AudioResult(
                    audio_file_path=file_path,
                    duration_seconds=duration,
                    file_size_bytes=file_size,
                    format=output_settings.format,
                    sample_rate=output_settings.sample_rate or 24000,
                    channels=1,
                    text_length=0,
                    voice_used="combined",
                    provider_cost=0.0,
                    metadata={
                        'provider': self.provider_name,
                        'combined_files': len(audio_files),
                        'silence_duration': silence_duration
                    }
                )

            # 使用简单的文件合并（实际实现可能需要音频处理库）
            combined_file = await self._combine_audio_simple(
                audio_files,
                output_settings.format,
                silence_duration
            )

            duration = await self._get_audio_duration(combined_file)
            file_size = os.path.getsize(combined_file)

            result = AudioResult(
                audio_file_path=combined_file,
                duration_seconds=duration,
                file_size_bytes=file_size,
                format=output_settings.format,
                sample_rate=output_settings.sample_rate or 24000,
                channels=1,
                text_length=0,
                voice_used="combined",
                provider_cost=0.0,
                metadata={
                    'provider': self.provider_name,
                    'combined_files': len(audio_files),
                    'silence_duration': silence_duration,
                    'combined_at': datetime.now().isoformat()
                }
            )

            worker_logger.info(
                f"音频文件合并完成",
                extra={
                    "provider": self.provider_name,
                    "output_duration": duration,
                    "output_size": file_size
                }
            )

            return result

        except Exception as e:
            worker_logger.error(
                f"音频文件合并失败: {e}",
                extra={"provider": self.provider_name}
            )
            raise TTSProviderError(f"音频合并失败: {str(e)}", self.provider_name)

    async def _save_audio_data(self, audio_data: bytes, format: str) -> str:
        """保存音频数据到临时文件"""
        # 创建临时文件
        with tempfile.NamedTemporaryFile(
            suffix=f'.{format}',
            delete=False,
            dir=self._get_temp_dir()
        ) as temp_file:
            temp_file.write(audio_data)
            return temp_file.name

    async def _get_audio_duration(self, file_path: str) -> float:
        """获取音频文件时长（秒）"""
        try:
            # 简单估算：基于文件大小（实际项目中应使用音频库）
            file_size = os.path.getsize(file_path)
            # MP3 文件大约 1MB = 60秒（128kbps）
            estimated_duration = file_size / (128 * 1024 / 8) * 60
            return max(1.0, estimated_duration)
        except Exception as e:
            worker_logger.warning(f"无法获取音频时长: {e}")
            return 10.0  # 默认值

    async def _combine_audio_simple(
        self,
        audio_files: List[str],
        format: str,
        silence_duration: float
    ) -> str:
        """简单的音频文件合并"""
        # 创建输出文件
        output_file = tempfile.NamedTemporaryFile(
            suffix=f'.{format}',
            delete=False,
            dir=self._get_temp_dir()
        ).name

        try:
            # 这里应该使用专业的音频处理库如 pydub 或 ffmpeg
            # 为了简化，这里只是简单的二进制合并（可能不适用于所有格式）
            with open(output_file, 'wb') as output:
                for i, audio_file in enumerate(audio_files):
                    with open(audio_file, 'rb') as input_file:
                        output.write(input_file.read())

                    # 在文件之间添加静音（这里只是占位符）
                    if i < len(audio_files) - 1:
                        # 实际实现需要插入适当的静音数据
                        pass

            return output_file

        except Exception as e:
            if os.path.exists(output_file):
                os.unlink(output_file)
            raise e

    def _get_temp_dir(self) -> str:
        """获取临时目录"""
        temp_dir = os.path.join(tempfile.gettempdir(), 'ppt_agent_audio')
        os.makedirs(temp_dir, exist_ok=True)
        return temp_dir

    def _estimate_cost(self, text: str) -> float:
        """估算语音合成成本"""
        char_count = len(text)
        # OpenAI TTS 按1000字符计费
        cost_per_1k_chars = self.pricing.get(self.model, 0.015)
        return (char_count / 1000) * cost_per_1k_chars

    def _calculate_actual_cost(self, text_length: int) -> float:
        """计算实际成本"""
        return self._estimate_cost("x" * text_length)

    def _handle_api_error(self, e: Exception) -> None:
        """处理API错误"""
        error_message = str(e)

        # 检查是否是速率限制错误
        if 'rate limit' in error_message.lower() or 'quota' in error_message.lower():
            retry_after = self._extract_retry_after(error_message)
            raise RateLimitError(
                f"OpenAI TTS API速率限制: {error_message}",
                self.provider_name,
                retry_after
            )

        # 检查是否是配置错误
        if 'api key' in error_message.lower() or 'unauthorized' in error_message.lower():
            raise ConfigurationError(
                f"OpenAI TTS API配置错误: {error_message}",
                self.provider_name
            )

        # 其他API错误
        raise APIError(
            f"OpenAI TTS API调用失败: {error_message}",
            self.provider_name
        )

    async def check_health(self) -> bool:
        """检查提供商健康状态"""
        try:
            # 使用简短文本进行健康检查
            test_voice = VoiceConfig(
                voice_id='alloy',
                name='Alloy',
                gender='neutral',
                language='en'
            )

            test_settings = AudioSettings(
                format='mp3',
                sample_rate=24000,
                speed=1.0
            )

            result = await self.synthesize_speech(
                "Health check test.",
                test_voice,
                test_settings
            )

            # 清理测试文件
            if os.path.exists(result.audio_file_path):
                os.unlink(result.audio_file_path)

            return True

        except Exception as e:
            worker_logger.error(
                f"OpenAI TTS 健康检查失败: {e}",
                extra={"provider": self.provider_name}
            )
            return False