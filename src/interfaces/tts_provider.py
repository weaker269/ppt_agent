"""
TTS（文本转语音）提供商抽象接口

定义了所有TTS服务提供商必须实现的标准接口，支持多种音频格式和语音配置。
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, BinaryIO
from dataclasses import dataclass
from enum import Enum
import io


class AudioFormat(Enum):
    """音频格式枚举"""
    MP3 = "mp3"
    WAV = "wav"
    OGG = "ogg"
    FLAC = "flac"
    AAC = "aac"


class VoiceGender(Enum):
    """声音性别枚举"""
    MALE = "male"
    FEMALE = "female"
    NEUTRAL = "neutral"


class SpeechSpeed(Enum):
    """语速枚举"""
    VERY_SLOW = 0.5
    SLOW = 0.75
    NORMAL = 1.0
    FAST = 1.25
    VERY_FAST = 1.5


@dataclass
class VoiceConfig:
    """语音配置数据结构"""
    voice_id: str
    name: str
    language: str
    gender: VoiceGender
    description: Optional[str] = None
    sample_rate: int = 22050
    supports_ssml: bool = False
    preview_url: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            'voice_id': self.voice_id,
            'name': self.name,
            'language': self.language,
            'gender': self.gender.value,
            'description': self.description,
            'sample_rate': self.sample_rate,
            'supports_ssml': self.supports_ssml,
            'preview_url': self.preview_url
        }


@dataclass
class AudioSettings:
    """音频生成设置"""
    format: AudioFormat = AudioFormat.MP3
    quality: str = "standard"  # standard, high, premium
    speed: SpeechSpeed = SpeechSpeed.NORMAL
    pitch: float = 1.0  # 音调 (0.5-2.0)
    volume: float = 1.0  # 音量 (0.0-1.0)
    sample_rate: int = 22050
    bitrate: Optional[int] = None  # kbps
    enable_ssml: bool = False  # 是否启用SSML标记

    def to_dict(self) -> Dict[str, Any]:
        return {
            'format': self.format.value,
            'quality': self.quality,
            'speed': self.speed.value,
            'pitch': self.pitch,
            'volume': self.volume,
            'sample_rate': self.sample_rate,
            'bitrate': self.bitrate,
            'enable_ssml': self.enable_ssml
        }


@dataclass
class AudioResult:
    """音频生成结果"""
    audio_data: bytes
    format: AudioFormat
    duration: float  # 秒
    size: int  # 字节
    sample_rate: int
    text_length: int  # 原始文本长度
    processing_time: float  # 处理时间（秒）
    cost: float  # 生成成本（美元）

    def save_to_file(self, file_path: str) -> None:
        """保存音频到文件"""
        with open(file_path, 'wb') as f:
            f.write(self.audio_data)

    def to_stream(self) -> BinaryIO:
        """转换为字节流"""
        return io.BytesIO(self.audio_data)

    def get_metadata(self) -> Dict[str, Any]:
        """获取音频元数据"""
        return {
            'format': self.format.value,
            'duration': self.duration,
            'size': self.size,
            'sample_rate': self.sample_rate,
            'text_length': self.text_length,
            'processing_time': self.processing_time,
            'cost': self.cost
        }


@dataclass
class TTSMetrics:
    """TTS提供商性能指标"""
    provider_name: str
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_audio_duration: float  # 总音频时长（秒）
    total_text_length: int  # 总文本长度
    average_processing_time: float  # 平均处理时间（秒）
    total_cost: float  # 总成本（美元）
    average_cost_per_minute: float  # 每分钟平均成本
    last_used: Optional[str] = None  # ISO格式时间戳


class TTSProvider(ABC):
    """TTS提供商抽象基类"""

    def __init__(self, **config):
        """
        初始化TTS提供商

        Args:
            **config: 提供商特定的配置参数
        """
        self.config = config
        self.provider_name = self.__class__.__name__.lower().replace('provider', '').replace('tts', '')

    @abstractmethod
    async def text_to_speech(
        self,
        text: str,
        voice_config: VoiceConfig,
        audio_settings: Optional[AudioSettings] = None
    ) -> AudioResult:
        """
        将文本转换为语音

        Args:
            text: 待转换的文本
            voice_config: 语音配置
            audio_settings: 音频设置（可选）

        Returns:
            AudioResult: 音频生成结果

        Raises:
            TTSProviderError: 转换失败时抛出
        """
        pass

    @abstractmethod
    async def get_available_voices(
        self,
        language: Optional[str] = None,
        gender: Optional[VoiceGender] = None
    ) -> List[VoiceConfig]:
        """
        获取可用的语音列表

        Args:
            language: 语言过滤（可选）
            gender: 性别过滤（可选）

        Returns:
            List[VoiceConfig]: 可用语音配置列表

        Raises:
            TTSProviderError: 获取失败时抛出
        """
        pass

    @abstractmethod
    async def estimate_cost(
        self,
        text: str,
        voice_config: VoiceConfig,
        audio_settings: Optional[AudioSettings] = None
    ) -> float:
        """
        估算文本转语音的成本

        Args:
            text: 待转换的文本
            voice_config: 语音配置
            audio_settings: 音频设置

        Returns:
            float: 预估成本（美元）
        """
        pass

    @abstractmethod
    async def estimate_duration(
        self,
        text: str,
        voice_config: VoiceConfig,
        audio_settings: Optional[AudioSettings] = None
    ) -> float:
        """
        估算音频时长

        Args:
            text: 待转换的文本
            voice_config: 语音配置
            audio_settings: 音频设置

        Returns:
            float: 预估时长（秒）
        """
        pass

    @abstractmethod
    def get_supported_formats(self) -> List[AudioFormat]:
        """
        获取支持的音频格式

        Returns:
            List[AudioFormat]: 支持的音频格式列表
        """
        pass

    @abstractmethod
    def get_supported_languages(self) -> List[str]:
        """
        获取支持的语言列表

        Returns:
            List[str]: 支持的语言代码列表（如 'en-US', 'zh-CN'）
        """
        pass

    @abstractmethod
    def get_provider_info(self) -> Dict[str, Any]:
        """
        获取提供商信息

        Returns:
            Dict[str, Any]: 提供商信息（名称、版本、能力等）
        """
        pass

    @abstractmethod
    def get_required_config_fields(self) -> List[str]:
        """
        获取必需的配置字段列表

        Returns:
            List[str]: 必需配置字段名称列表
        """
        pass

    # 通用方法
    def validate_config(self) -> bool:
        """
        验证提供商配置是否有效

        Returns:
            bool: 配置是否有效
        """
        required_fields = self.get_required_config_fields()
        for field in required_fields:
            if field not in self.config or not self.config[field]:
                return False
        return True

    async def health_check(self) -> bool:
        """
        健康检查

        Returns:
            bool: 提供商是否健康可用
        """
        try:
            # 默认实现：验证配置并获取语音列表
            if not self.validate_config():
                return False
            voices = await self.get_available_voices()
            return len(voices) > 0
        except Exception:
            return False

    def split_text_for_processing(
        self,
        text: str,
        max_length: int = 4000
    ) -> List[str]:
        """
        将长文本分割为适合处理的块

        Args:
            text: 原始文本
            max_length: 最大长度

        Returns:
            List[str]: 分割后的文本块列表
        """
        if len(text) <= max_length:
            return [text]

        chunks = []
        sentences = text.split('。')  # 按句号分割中文
        if len(sentences) == 1:
            sentences = text.split('.')  # 按句号分割英文

        current_chunk = ""
        for sentence in sentences:
            if len(current_chunk) + len(sentence) + 1 <= max_length:
                if current_chunk:
                    current_chunk += "。" + sentence if '。' in text else ". " + sentence
                else:
                    current_chunk = sentence
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = sentence

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    async def concatenate_audio(
        self,
        audio_chunks: List[AudioResult],
        output_format: AudioFormat = AudioFormat.MP3
    ) -> AudioResult:
        """
        合并多个音频块

        Args:
            audio_chunks: 音频块列表
            output_format: 输出格式

        Returns:
            AudioResult: 合并后的音频结果

        Note:
            基础实现只是简单拼接字节，具体提供商可以重写此方法实现更复杂的音频处理
        """
        if not audio_chunks:
            raise TTSProviderError("No audio chunks to concatenate", self.provider_name)

        # 简单的字节拼接（适用于同格式音频）
        concatenated_data = b""
        total_duration = 0.0
        total_size = 0
        total_cost = 0.0
        total_text_length = 0
        total_processing_time = 0.0

        for chunk in audio_chunks:
            concatenated_data += chunk.audio_data
            total_duration += chunk.duration
            total_size += chunk.size
            total_cost += chunk.cost
            total_text_length += chunk.text_length
            total_processing_time += chunk.processing_time

        return AudioResult(
            audio_data=concatenated_data,
            format=output_format,
            duration=total_duration,
            size=total_size,
            sample_rate=audio_chunks[0].sample_rate,
            text_length=total_text_length,
            processing_time=total_processing_time,
            cost=total_cost
        )


class TTSProviderError(Exception):
    """TTS提供商异常基类"""

    def __init__(self, message: str, provider_name: str):
        self.message = message
        self.provider_name = provider_name
        super().__init__(f"[{provider_name}] {message}")


class TTSConfigurationError(TTSProviderError):
    """TTS配置错误"""
    pass


class TTSAPIError(TTSProviderError):
    """TTS API调用错误"""

    def __init__(self, message: str, provider_name: str, status_code: int = None):
        self.status_code = status_code
        super().__init__(message, provider_name)


class TTSRateLimitError(TTSProviderError):
    """TTS速率限制错误"""

    def __init__(self, message: str, provider_name: str, retry_after: int = None):
        self.retry_after = retry_after
        super().__init__(message, provider_name)


class TTSQuotaExceededError(TTSProviderError):
    """TTS配额超限错误"""
    pass


class UnsupportedFormatError(TTSProviderError):
    """不支持的格式错误"""
    pass


class TextTooLongError(TTSProviderError):
    """文本过长错误"""

    def __init__(self, message: str, provider_name: str, max_length: int, actual_length: int):
        self.max_length = max_length
        self.actual_length = actual_length
        super().__init__(message, provider_name)