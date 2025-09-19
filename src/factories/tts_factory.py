"""
TTS提供商工厂模块

实现工厂模式的TTS提供商管理系统，支持动态注册、创建和智能路由。
"""

from typing import Dict, List, Type, Optional, Any
import asyncio
from loguru import logger

from src.interfaces.tts_provider import TTSProvider, TTSProviderError, VoiceConfig, AudioSettings
from src.config.settings import settings


class TTSProviderFactory:
    """TTS提供商工厂类"""

    _registry: Dict[str, Type[TTSProvider]] = {}
    _instances: Dict[str, TTSProvider] = {}
    _health_status: Dict[str, bool] = {}
    _voice_cache: Dict[str, List[VoiceConfig]] = {}

    @classmethod
    def register(cls, name: str, provider_class: Type[TTSProvider]) -> None:
        """
        注册TTS提供商

        Args:
            name: 提供商名称
            provider_class: 提供商类
        """
        cls._registry[name] = provider_class
        logger.info(f"TTS提供商已注册: {name} -> {provider_class.__name__}")

    @classmethod
    def unregister(cls, name: str) -> None:
        """
        注销TTS提供商

        Args:
            name: 提供商名称
        """
        if name in cls._registry:
            del cls._registry[name]
            logger.info(f"TTS提供商已注销: {name}")

        if name in cls._instances:
            del cls._instances[name]

        if name in cls._health_status:
            del cls._health_status[name]

        if name in cls._voice_cache:
            del cls._voice_cache[name]

    @classmethod
    def get_registered_providers(cls) -> List[str]:
        """
        获取已注册的提供商列表

        Returns:
            List[str]: 提供商名称列表
        """
        return list(cls._registry.keys())

    @classmethod
    def create_provider(cls, provider_name: str = None) -> TTSProvider:
        """
        创建TTS提供商实例

        Args:
            provider_name: 提供商名称，如果为None则使用默认提供商

        Returns:
            TTSProvider: 提供商实例

        Raises:
            TTSProviderError: 创建失败时抛出
        """
        if not provider_name:
            provider_name = settings.tts_default_provider

        if provider_name not in cls._registry:
            available_providers = ", ".join(cls._registry.keys())
            raise TTSProviderError(
                f"未知的TTS提供商: {provider_name}. 可用提供商: {available_providers}",
                provider_name
            )

        # 如果已有实例则直接返回
        if provider_name in cls._instances:
            return cls._instances[provider_name]

        try:
            provider_class = cls._registry[provider_name]
            provider_config = settings.get_tts_provider_config(provider_name)

            if not provider_config:
                raise TTSProviderError(
                    f"提供商 {provider_name} 的配置不完整",
                    provider_name
                )

            instance = provider_class(**provider_config)

            # 验证配置
            if not instance.validate_config():
                missing_fields = instance.get_required_config_fields()
                raise TTSProviderError(
                    f"提供商 {provider_name} 配置验证失败，缺少必要字段: {missing_fields}",
                    provider_name
                )

            # 缓存实例
            cls._instances[provider_name] = instance
            logger.info(f"TTS提供商实例已创建: {provider_name}")

            return instance

        except Exception as e:
            logger.error(f"创建TTS提供商 {provider_name} 失败: {e}")
            if isinstance(e, TTSProviderError):
                raise
            raise TTSProviderError(f"创建提供商失败: {str(e)}", provider_name)

    @classmethod
    def create_with_fallback(cls, primary_provider: str = None) -> List[TTSProvider]:
        """
        创建主提供商和备选提供商链

        Args:
            primary_provider: 主要提供商名称

        Returns:
            List[TTSProvider]: 按优先级排序的提供商列表
        """
        providers = []

        # 确定主要提供商
        if not primary_provider:
            primary_provider = settings.tts_default_provider

        # 尝试创建主要提供商
        try:
            primary = cls.create_provider(primary_provider)
            providers.append(primary)
            logger.info(f"主要TTS提供商已创建: {primary_provider}")
        except Exception as e:
            logger.warning(f"创建主要TTS提供商 {primary_provider} 失败: {e}")

        # 创建备选提供商
        fallback_providers = settings.tts_fallback_providers
        for fallback_name in fallback_providers:
            if fallback_name == primary_provider:
                continue  # 跳过已创建的主要提供商

            try:
                fallback = cls.create_provider(fallback_name)
                providers.append(fallback)
                logger.info(f"备选TTS提供商已创建: {fallback_name}")
            except Exception as e:
                logger.warning(f"创建备选TTS提供商 {fallback_name} 失败: {e}")

        if not providers:
            raise TTSProviderError(
                "无法创建任何可用的TTS提供商",
                "factory"
            )

        return providers

    @classmethod
    async def health_check_all(cls) -> Dict[str, bool]:
        """
        对所有注册的提供商进行健康检查

        Returns:
            Dict[str, bool]: 提供商名称和健康状态的映射
        """
        tasks = []
        provider_names = []

        for name in cls._registry.keys():
            try:
                provider = cls.create_provider(name)
                tasks.append(provider.health_check())
                provider_names.append(name)
            except Exception as e:
                logger.warning(f"跳过提供商 {name} 的健康检查: {e}")
                cls._health_status[name] = False

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for name, result in zip(provider_names, results):
                if isinstance(result, Exception):
                    cls._health_status[name] = False
                    logger.error(f"TTS提供商 {name} 健康检查失败: {result}")
                else:
                    cls._health_status[name] = bool(result)
                    status = "健康" if result else "不健康"
                    logger.info(f"TTS提供商 {name} 状态: {status}")

        return cls._health_status.copy()

    @classmethod
    async def load_all_voices(cls) -> Dict[str, List[VoiceConfig]]:
        """
        加载所有提供商的语音配置

        Returns:
            Dict[str, List[VoiceConfig]]: 提供商和语音配置的映射
        """
        for name in cls._registry.keys():
            if name in cls._voice_cache:
                continue  # 已缓存

            try:
                provider = cls.create_provider(name)
                voices = await provider.get_available_voices()
                cls._voice_cache[name] = voices
                logger.info(f"已加载TTS提供商 {name} 的 {len(voices)} 个语音")
            except Exception as e:
                logger.warning(f"加载TTS提供商 {name} 的语音失败: {e}")
                cls._voice_cache[name] = []

        return cls._voice_cache.copy()

    @classmethod
    def get_health_status(cls, provider_name: str = None) -> Dict[str, bool]:
        """
        获取提供商健康状态

        Args:
            provider_name: 提供商名称，如果为None则返回所有提供商状态

        Returns:
            Dict[str, bool]: 健康状态映射
        """
        if provider_name:
            return {provider_name: cls._health_status.get(provider_name, False)}
        return cls._health_status.copy()

    @classmethod
    def get_healthy_providers(cls) -> List[str]:
        """
        获取健康的提供商列表

        Returns:
            List[str]: 健康提供商名称列表
        """
        return [
            name for name, status in cls._health_status.items()
            if status
        ]

    @classmethod
    def get_provider_info_all(cls) -> Dict[str, Any]:
        """
        获取所有提供商的信息

        Returns:
            Dict[str, Any]: 提供商信息映射
        """
        info = {}
        for name in cls._registry.keys():
            try:
                provider = cls.create_provider(name)
                voice_count = len(cls._voice_cache.get(name, []))
                info[name] = {
                    'info': provider.get_provider_info(),
                    'health': cls._health_status.get(name, False),
                    'config_valid': provider.validate_config(),
                    'voice_count': voice_count,
                    'supported_formats': [fmt.value for fmt in provider.get_supported_formats()],
                    'supported_languages': provider.get_supported_languages()
                }
            except Exception as e:
                info[name] = {
                    'error': str(e),
                    'health': False,
                    'config_valid': False,
                    'voice_count': 0
                }
        return info

    @classmethod
    def find_voice_by_criteria(
        cls,
        language: str = None,
        gender: str = None,
        provider_preference: List[str] = None
    ) -> Optional[tuple[str, VoiceConfig]]:
        """
        根据条件查找最适合的语音

        Args:
            language: 语言代码（如 'zh-CN', 'en-US'）
            gender: 性别偏好 ('male', 'female', 'neutral')
            provider_preference: 提供商优先级列表

        Returns:
            Optional[tuple[str, VoiceConfig]]: (提供商名称, 语音配置) 或 None
        """
        if not provider_preference:
            provider_preference = [settings.tts_default_provider] + settings.tts_fallback_providers

        for provider_name in provider_preference:
            if provider_name not in cls._voice_cache:
                continue

            voices = cls._voice_cache[provider_name]
            for voice in voices:
                # 语言匹配
                if language and not voice.language.startswith(language.split('-')[0]):
                    continue

                # 性别匹配
                if gender and voice.gender.value != gender:
                    continue

                # 找到匹配的语音
                return provider_name, voice

        return None

    @classmethod
    def clear_cache(cls) -> None:
        """清除提供商实例和语音缓存"""
        cls._instances.clear()
        cls._health_status.clear()
        cls._voice_cache.clear()
        logger.info("TTS提供商缓存已清除")

    @classmethod
    def get_best_available_provider(
        cls,
        exclude: List[str] = None,
        cost_priority: bool = False
    ) -> Optional[str]:
        """
        获取最佳可用提供商

        Args:
            exclude: 要排除的提供商列表
            cost_priority: 是否优先考虑成本

        Returns:
            Optional[str]: 最佳提供商名称，如果没有可用提供商则返回None
        """
        exclude = exclude or []
        healthy_providers = cls.get_healthy_providers()

        # 过滤掉排除的提供商
        available = [p for p in healthy_providers if p not in exclude]

        if not available:
            return None

        # 如果优先考虑成本，可以在这里实现成本比较逻辑
        if cost_priority:
            # 简单的成本优先级（可以根据实际情况调整）
            cost_order = ['azure', 'openai', 'elevenlabs']
            for provider in cost_order:
                if provider in available:
                    return provider

        # 优先返回默认提供商
        if settings.tts_default_provider in available:
            return settings.tts_default_provider

        # 其次返回备选提供商中的第一个
        for fallback in settings.tts_fallback_providers:
            if fallback in available:
                return fallback

        # 最后返回任意可用提供商
        return available[0]


class TTSProviderRouter:
    """TTS提供商智能路由器"""

    def __init__(self):
        self.providers = TTSProviderFactory.create_with_fallback()
        self.current_index = 0
        self.failed_providers = set()
        self.cost_tracking = {}

    async def execute_with_fallback(self, operation: str, *args, **kwargs):
        """
        使用故障转移机制执行TTS操作

        Args:
            operation: 操作方法名
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            操作结果

        Raises:
            TTSProviderError: 所有提供商都失败时抛出
        """
        last_exception = None

        for attempt in range(len(self.providers)):
            provider = self.providers[self.current_index]
            provider_name = provider.provider_name

            # 跳过已知失败的提供商
            if provider_name in self.failed_providers:
                self._switch_provider()
                continue

            try:
                logger.info(f"使用TTS提供商 {provider_name} 执行操作: {operation}")

                # 执行操作
                method = getattr(provider, operation)
                result = await method(*args, **kwargs)

                logger.info(f"TTS提供商 {provider_name} 操作成功")

                # 记录成本（如果结果包含成本信息）
                if hasattr(result, 'cost'):
                    self._track_cost(provider_name, result.cost)

                return result

            except Exception as e:
                last_exception = e
                logger.warning(f"TTS提供商 {provider_name} 操作失败: {e}")

                # 标记提供商为失败状态
                self.failed_providers.add(provider_name)
                self._switch_provider()

                # 如果是配置错误，直接跳过
                if isinstance(e, TTSProviderError):
                    continue

        # 所有提供商都失败了
        raise TTSProviderError(
            f"所有TTS提供商都无法执行操作 {operation}: {last_exception}",
            "router"
        )

    def _switch_provider(self):
        """切换到下一个提供商"""
        self.current_index = (self.current_index + 1) % len(self.providers)

    def _track_cost(self, provider_name: str, cost: float):
        """记录成本"""
        if provider_name not in self.cost_tracking:
            self.cost_tracking[provider_name] = 0.0
        self.cost_tracking[provider_name] += cost

    def reset_failed_providers(self):
        """重置失败提供商状态"""
        self.failed_providers.clear()
        logger.info("TTS提供商失败状态已重置")

    def get_current_provider_name(self) -> str:
        """获取当前提供商名称"""
        if self.providers:
            return self.providers[self.current_index].provider_name
        return "none"

    def get_cost_summary(self) -> Dict[str, float]:
        """获取成本汇总"""
        return self.cost_tracking.copy()

    def choose_best_provider_for_task(
        self,
        text_length: int,
        language: str = None,
        cost_priority: bool = False
    ) -> Optional[str]:
        """
        根据任务特征选择最佳提供商

        Args:
            text_length: 文本长度
            language: 语言代码
            cost_priority: 是否优先考虑成本

        Returns:
            Optional[str]: 最佳提供商名称
        """
        available_providers = [
            p.provider_name for p in self.providers
            if p.provider_name not in self.failed_providers
        ]

        if not available_providers:
            return None

        # 根据文本长度和成本优先级选择提供商
        if cost_priority and text_length > 10000:
            # 长文本优先选择成本较低的提供商
            return TTSProviderFactory.get_best_available_provider(
                exclude=list(self.failed_providers),
                cost_priority=True
            )

        # 默认选择逻辑
        return available_providers[0]


# 自动注册提供商的装饰器
def register_tts_provider(name: str):
    """
    TTS提供商注册装饰器

    Args:
        name: 提供商名称
    """
    def decorator(provider_class: Type[TTSProvider]):
        TTSProviderFactory.register(name, provider_class)
        return provider_class
    return decorator


# 自动注册所有可用的TTS提供商
def register_all_providers():
    """注册所有可用的TTS提供商"""
    try:
        from src.providers.tts.openai_tts_provider import OpenAITTSProvider
        TTSProviderFactory.register("openai_tts", OpenAITTSProvider)
        logger.info("OpenAI TTS 提供商已注册")
    except Exception as e:
        logger.warning(f"注册 OpenAI TTS 提供商失败: {e}")

    try:
        from src.providers.tts.elevenlabs_provider import ElevenLabsProvider
        TTSProviderFactory.register("elevenlabs", ElevenLabsProvider)
        logger.info("ElevenLabs 提供商已注册")
    except Exception as e:
        logger.warning(f"注册 ElevenLabs 提供商失败: {e}")


# 在模块加载时自动注册
register_all_providers()