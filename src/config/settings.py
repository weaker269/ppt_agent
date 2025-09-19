"""
应用配置模块

基于Pydantic Settings的环境变量配置管理系统，支持多种AI模型和TTS服务提供商的配置。
"""

from typing import List, Optional
from pydantic import BaseSettings, Field, validator
import os
from pathlib import Path


class Settings(BaseSettings):
    """应用配置类"""

    # ===================
    # 基础配置
    # ===================
    app_name: str = Field(default="PPT-Agent", env="APP_NAME")
    app_version: str = Field(default="1.0.0", env="APP_VERSION")
    environment: str = Field(default="development", env="ENVIRONMENT")
    debug: bool = Field(default=False, env="DEBUG")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")

    # ===================
    # 数据库配置
    # ===================
    database_url: str = Field(..., env="DATABASE_URL")
    database_pool_size: int = Field(default=10, env="DATABASE_POOL_SIZE")
    database_max_overflow: int = Field(default=20, env="DATABASE_MAX_OVERFLOW")

    # ===================
    # Redis配置
    # ===================
    redis_url: str = Field(..., env="REDIS_URL")
    celery_broker_url: str = Field(..., env="CELERY_BROKER_URL")
    celery_result_backend: str = Field(..., env="CELERY_RESULT_BACKEND")

    # ===================
    # AI配置
    # ===================
    ai_default_provider: str = Field(default="openai", env="AI_DEFAULT_PROVIDER")
    ai_fallback_providers: List[str] = Field(
        default_factory=lambda: ["gemini", "claude"],
        env="AI_FALLBACK_PROVIDERS"
    )
    ai_max_retries: int = Field(default=3, env="AI_MAX_RETRIES")
    ai_timeout: int = Field(default=30, env="AI_TIMEOUT")

    # OpenAI配置
    openai_api_key: Optional[str] = Field(None, env="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4", env="OPENAI_MODEL")
    openai_max_tokens: int = Field(default=4000, env="OPENAI_MAX_TOKENS")
    openai_temperature: float = Field(default=0.7, env="OPENAI_TEMPERATURE")

    # Gemini配置
    gemini_api_key: Optional[str] = Field(None, env="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-pro", env="GEMINI_MODEL")
    gemini_max_tokens: int = Field(default=4000, env="GEMINI_MAX_TOKENS")

    # Claude配置
    anthropic_api_key: Optional[str] = Field(None, env="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(default="claude-3-sonnet-20240229", env="ANTHROPIC_MODEL")

    # ===================
    # TTS配置
    # ===================
    tts_default_provider: str = Field(default="openai", env="TTS_DEFAULT_PROVIDER")
    tts_fallback_providers: List[str] = Field(
        default_factory=lambda: ["elevenlabs", "azure"],
        env="TTS_FALLBACK_PROVIDERS"
    )

    # OpenAI TTS配置
    openai_tts_voice: str = Field(default="alloy", env="OPENAI_TTS_VOICE")
    openai_tts_quality: str = Field(default="hd", env="OPENAI_TTS_QUALITY")

    # ElevenLabs配置
    elevenlabs_api_key: Optional[str] = Field(None, env="ELEVENLABS_API_KEY")
    elevenlabs_voice_id: str = Field(default="pNInz6obpgDQGcFmaJgB", env="ELEVENLABS_VOICE_ID")
    elevenlabs_model: str = Field(default="eleven_multilingual_v2", env="ELEVENLABS_MODEL")

    # Azure TTS配置
    azure_tts_key: Optional[str] = Field(None, env="AZURE_TTS_KEY")
    azure_tts_region: str = Field(default="eastus", env="AZURE_TTS_REGION")
    azure_tts_voice: str = Field(default="zh-CN-XiaoxiaoNeural", env="AZURE_TTS_VOICE")

    # ===================
    # 任务配置
    # ===================
    max_file_size_mb: int = Field(default=10, env="MAX_FILE_SIZE_MB")
    allowed_file_types: List[str] = Field(
        default_factory=lambda: ["txt", "md"],
        env="ALLOWED_FILE_TYPES"
    )

    # 超时设置（秒）
    document_parse_timeout: int = Field(default=300, env="DOCUMENT_PARSE_TIMEOUT")
    slide_generation_timeout: int = Field(default=600, env="SLIDE_GENERATION_TIMEOUT")
    tts_generation_timeout: int = Field(default=900, env="TTS_GENERATION_TIMEOUT")
    total_task_timeout: int = Field(default=1800, env="TOTAL_TASK_TIMEOUT")

    # 质量控制
    quality_score_threshold: float = Field(default=0.8, env="QUALITY_SCORE_THRESHOLD")
    max_quality_retries: int = Field(default=3, env="MAX_QUALITY_RETRIES")

    # ===================
    # 性能配置
    # ===================
    max_concurrent_tasks: int = Field(default=5, env="MAX_CONCURRENT_TASKS")
    worker_concurrency: int = Field(default=4, env="WORKER_CONCURRENCY")

    # 成本控制
    max_cost_per_task: float = Field(default=5.0, env="MAX_COST_PER_TASK")
    cost_alert_threshold: float = Field(default=100.0, env="COST_ALERT_THRESHOLD")

    # 监控配置
    metrics_enabled: bool = Field(default=True, env="METRICS_ENABLED")
    metrics_export_interval: int = Field(default=60, env="METRICS_EXPORT_INTERVAL")

    # ===================
    # 安全配置
    # ===================
    secret_key: str = Field(..., env="SECRET_KEY")
    access_token_expire_minutes: int = Field(default=30, env="ACCESS_TOKEN_EXPIRE_MINUTES")
    api_rate_limit: str = Field(default="100/minute", env="API_RATE_LIMIT")

    # ===================
    # 服务器配置
    # ===================
    host: str = Field(default="0.0.0.0", env="HOST")
    port: int = Field(default=8000, env="PORT")
    workers: int = Field(default=4, env="WORKERS")

    # ===================
    # 验证器
    # ===================
    @validator('ai_fallback_providers', pre=True)
    def parse_ai_fallback_providers(cls, v):
        if isinstance(v, str):
            return [provider.strip() for provider in v.split(',') if provider.strip()]
        return v

    @validator('tts_fallback_providers', pre=True)
    def parse_tts_fallback_providers(cls, v):
        if isinstance(v, str):
            return [provider.strip() for provider in v.split(',') if provider.strip()]
        return v

    @validator('allowed_file_types', pre=True)
    def parse_allowed_file_types(cls, v):
        if isinstance(v, str):
            return [file_type.strip() for file_type in v.split(',') if file_type.strip()]
        return v

    @validator('environment')
    def validate_environment(cls, v):
        allowed_envs = ['development', 'staging', 'production']
        if v not in allowed_envs:
            raise ValueError(f'Environment must be one of: {allowed_envs}')
        return v

    @validator('quality_score_threshold')
    def validate_quality_threshold(cls, v):
        if not 0.0 <= v <= 1.0:
            raise ValueError('Quality score threshold must be between 0.0 and 1.0')
        return v

    # ===================
    # 属性方法
    # ===================
    @property
    def is_development(self) -> bool:
        """是否为开发环境"""
        return self.environment == "development"

    @property
    def is_production(self) -> bool:
        """是否为生产环境"""
        return self.environment == "production"

    @property
    def max_file_size_bytes(self) -> int:
        """最大文件大小（字节）"""
        return self.max_file_size_mb * 1024 * 1024

    def get_ai_provider_config(self, provider_name: str) -> dict:
        """获取AI提供商配置"""
        config_map = {
            'openai': {
                'api_key': self.openai_api_key,
                'model': self.openai_model,
                'max_tokens': self.openai_max_tokens,
                'temperature': self.openai_temperature,
            },
            'gemini': {
                'api_key': self.gemini_api_key,
                'model': self.gemini_model,
                'max_tokens': self.gemini_max_tokens,
            },
            'claude': {
                'api_key': self.anthropic_api_key,
                'model': self.anthropic_model,
            }
        }
        return config_map.get(provider_name, {})

    def get_tts_provider_config(self, provider_name: str) -> dict:
        """获取TTS提供商配置"""
        config_map = {
            'openai': {
                'api_key': self.openai_api_key,
                'voice': self.openai_tts_voice,
                'quality': self.openai_tts_quality,
            },
            'elevenlabs': {
                'api_key': self.elevenlabs_api_key,
                'voice_id': self.elevenlabs_voice_id,
                'model': self.elevenlabs_model,
            },
            'azure': {
                'subscription_key': self.azure_tts_key,
                'region': self.azure_tts_region,
                'voice': self.azure_tts_voice,
            }
        }
        return config_map.get(provider_name, {})

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

        # 支持从多个env文件加载
        @classmethod
        def prepare_field_env_vars(cls, field_name: str, field_info):
            """准备环境变量名"""
            env_vars = []
            if field_info.field_info.extra.get("env"):
                env_vars.append(field_info.field_info.extra["env"])
            env_vars.append(field_name.upper())
            return env_vars


# 创建全局设置实例
def get_settings() -> Settings:
    """获取设置实例（支持缓存）"""
    return Settings()


# 全局设置对象
settings = get_settings()


# 用于依赖注入的设置提供器
def get_settings_dependency() -> Settings:
    """FastAPI依赖注入用的设置提供器"""
    return settings