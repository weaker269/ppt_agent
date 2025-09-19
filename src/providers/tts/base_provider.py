"""
TTS提供商基础实现类

提供通用的TTS提供商功能实现，包括成本估算、错误处理等。
"""

import time
import re
import os
import tempfile
from typing import Dict, List, Any, Optional
from datetime import datetime

from src.interfaces.tts_provider import (
    TTSProvider,
    VoiceConfig,
    AudioSettings,
    AudioResult,
    TTSProviderError,
    APIError,
    RateLimitError,
    ConfigurationError
)
from src.config.logging import worker_logger


class BaseTTSProvider(TTSProvider):
    """TTS提供商基础实现类"""

    def __init__(self, **config):
        super().__init__(**config)
        self.request_count = 0
        self.total_cost = 0.0
        self.total_characters = 0
        self.total_duration = 0.0
        self.last_request_time = None

    def get_provider_info(self) -> Dict[str, Any]:
        """获取提供商基础信息"""
        return {
            'provider_name': self.provider_name,
            'version': '1.0.0',
            'request_count': self.request_count,
            'total_cost': self.total_cost,
            'total_characters': self.total_characters,
            'total_duration_seconds': self.total_duration,
            'last_request_time': self.last_request_time,
            'supported_voices': len(self.get_supported_voices()),
            'supported_formats': self.get_supported_formats()
        }

    def _track_request(self, cost: float = 0.0, characters: int = 0, duration: float = 0.0):
        """跟踪请求统计"""
        self.request_count += 1
        self.total_cost += cost
        self.total_characters += characters
        self.total_duration += duration
        self.last_request_time = datetime.now().isoformat()

    def _validate_voice_config(self, voice_config: VoiceConfig) -> bool:
        """验证声音配置"""
        if not voice_config.voice_id:
            return False

        supported_voices = self.get_supported_voices()
        supported_voice_ids = [v.voice_id for v in supported_voices]

        return voice_config.voice_id in supported_voice_ids

    def _validate_audio_settings(self, audio_settings: AudioSettings) -> bool:
        """验证音频设置"""
        if not audio_settings.format:
            return False

        supported_formats = self.get_supported_formats()
        if audio_settings.format not in supported_formats:
            return False

        # 验证采样率范围
        if audio_settings.sample_rate:
            if not (8000 <= audio_settings.sample_rate <= 48000):
                return False

        # 验证语速范围
        if audio_settings.speed:
            if not (0.25 <= audio_settings.speed <= 4.0):
                return False

        return True

    def _sanitize_text(self, text: str) -> str:
        """清理和预处理文本"""
        if not text:
            return ""

        # 移除过长的空白
        text = re.sub(r'\s+', ' ', text)

        # 移除控制字符
        text = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text)

        # 确保文本长度合理
        max_length = 4000  # 大多数TTS服务的限制
        if len(text) > max_length:
            worker_logger.warning(
                f"文本过长，截断到 {max_length} 字符",
                extra={"provider": self.provider_name}
            )
            text = text[:max_length]

        return text.strip()

    def _split_long_text(self, text: str, max_chunk_size: int = 3000) -> List[str]:
        """将长文本分割为合适的块"""
        if len(text) <= max_chunk_size:
            return [text]

        chunks = []
        sentences = re.split(r'[.!?。！？]\s*', text)
        current_chunk = ""

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            # 如果单个句子就超过限制，强制分割
            if len(sentence) > max_chunk_size:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                    current_chunk = ""

                # 按词或字符分割
                words = sentence.split()
                temp_chunk = ""
                for word in words:
                    if len(temp_chunk + " " + word) <= max_chunk_size:
                        temp_chunk += " " + word if temp_chunk else word
                    else:
                        if temp_chunk:
                            chunks.append(temp_chunk.strip())
                        temp_chunk = word

                if temp_chunk:
                    current_chunk = temp_chunk
            else:
                # 检查是否会超过限制
                test_chunk = current_chunk + ". " + sentence if current_chunk else sentence
                if len(test_chunk) <= max_chunk_size:
                    current_chunk = test_chunk
                else:
                    if current_chunk:
                        chunks.append(current_chunk.strip())
                    current_chunk = sentence

        if current_chunk:
            chunks.append(current_chunk.strip())

        return [chunk for chunk in chunks if chunk.strip()]

    def _estimate_duration(self, text: str, words_per_minute: int = 180) -> float:
        """估算语音时长（秒）"""
        word_count = len(text.split())
        return (word_count / words_per_minute) * 60

    def _extract_retry_after(self, error_message: str) -> Optional[int]:
        """从错误消息中提取重试等待时间"""
        import re
        match = re.search(r'retry.*?(\d+)', error_message.lower())
        if match:
            return int(match.group(1))
        return None

    def _should_retry(self, error: Exception, attempt: int, max_retries: int = 3) -> bool:
        """判断是否应该重试"""
        if attempt >= max_retries:
            return False

        # 可重试的错误类型
        retryable_errors = [
            'timeout',
            'connection',
            'temporary',
            'server error',
            '5',  # 5xx errors
        ]

        error_message = str(error).lower()
        return any(keyword in error_message for keyword in retryable_errors)

    def _create_temp_audio_file(self, format: str, content: bytes = None) -> str:
        """创建临时音频文件"""
        temp_dir = self._get_temp_dir()
        temp_file = tempfile.NamedTemporaryFile(
            suffix=f'.{format}',
            delete=False,
            dir=temp_dir
        )

        if content:
            temp_file.write(content)

        temp_file.close()
        return temp_file.name

    def _get_temp_dir(self) -> str:
        """获取临时目录"""
        temp_dir = os.path.join(tempfile.gettempdir(), 'ppt_agent_tts')
        os.makedirs(temp_dir, exist_ok=True)
        return temp_dir

    def _cleanup_temp_files(self, max_age_hours: int = 24):
        """清理过期的临时文件"""
        try:
            temp_dir = self._get_temp_dir()
            if not os.path.exists(temp_dir):
                return

            now = datetime.now()
            max_age_seconds = max_age_hours * 3600

            for filename in os.listdir(temp_dir):
                file_path = os.path.join(temp_dir, filename)
                if os.path.isfile(file_path):
                    # 检查文件年龄
                    file_mtime = datetime.fromtimestamp(os.path.getmtime(file_path))
                    age_seconds = (now - file_mtime).total_seconds()

                    if age_seconds > max_age_seconds:
                        try:
                            os.unlink(file_path)
                            worker_logger.debug(
                                f"清理过期临时文件: {filename}",
                                extra={"provider": self.provider_name}
                            )
                        except Exception as e:
                            worker_logger.warning(
                                f"清理临时文件失败: {filename}, {e}",
                                extra={"provider": self.provider_name}
                            )

        except Exception as e:
            worker_logger.warning(
                f"清理临时文件目录失败: {e}",
                extra={"provider": self.provider_name}
            )

    def _calculate_basic_cost(self, text_length: int, base_rate: float = 0.01) -> float:
        """基础成本计算"""
        # 按字符数计算基础成本
        return (text_length / 1000) * base_rate

    def _get_voice_by_criteria(
        self,
        gender: Optional[str] = None,
        language: Optional[str] = None,
        preferred_name: Optional[str] = None
    ) -> Optional[VoiceConfig]:
        """根据条件获取合适的声音"""
        voices = self.get_supported_voices()

        # 如果指定了名称，优先匹配
        if preferred_name:
            for voice in voices:
                if voice.name.lower() == preferred_name.lower() or voice.voice_id.lower() == preferred_name.lower():
                    return voice

        # 根据性别和语言过滤
        filtered_voices = voices
        if gender:
            filtered_voices = [v for v in filtered_voices if v.gender.lower() == gender.lower()]

        if language:
            filtered_voices = [v for v in filtered_voices if v.language.lower() == language.lower()]

        # 返回第一个匹配的声音
        return filtered_voices[0] if filtered_voices else None

    def create_default_voice_config(self) -> VoiceConfig:
        """创建默认声音配置"""
        voices = self.get_supported_voices()
        if not voices:
            raise ConfigurationError(
                "提供商没有支持的声音配置",
                self.provider_name
            )

        # 返回第一个可用的声音
        return voices[0]

    def create_default_audio_settings(self) -> AudioSettings:
        """创建默认音频设置"""
        supported_formats = self.get_supported_formats()
        default_format = 'mp3' if 'mp3' in supported_formats else supported_formats[0]

        return AudioSettings(
            format=default_format,
            sample_rate=24000,
            speed=1.0,
            volume=1.0
        )