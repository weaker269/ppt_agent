"""
AI提供商抽象接口

定义了所有AI模型提供商必须实现的标准接口，支持文档解析、内容生成和质量评估功能。
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class ProcessingStage(Enum):
    """处理阶段枚举"""
    DOCUMENT_PARSING = "document_parsing"
    CONTENT_GENERATION = "content_generation"
    QUALITY_EVALUATION = "quality_evaluation"
    CONTENT_OPTIMIZATION = "content_optimization"


@dataclass
class DocumentSection:
    """文档分块数据结构"""
    title: str
    content: str
    level: int  # 标题级别 (1-6)
    order: int  # 在文档中的顺序
    parent_section: Optional[str] = None  # 父级章节标题
    subsections: List[str] = None  # 子章节标题列表

    def __post_init__(self):
        if self.subsections is None:
            self.subsections = []


@dataclass
class SlideContent:
    """幻灯片内容数据结构"""
    title: str
    bullet_points: List[str]
    speaker_notes: str
    slide_number: int
    section_reference: str  # 对应的文档章节标题

    def to_dict(self) -> Dict[str, Any]:
        return {
            'title': self.title,
            'bullet_points': self.bullet_points,
            'speaker_notes': self.speaker_notes,
            'slide_number': self.slide_number,
            'section_reference': self.section_reference
        }


@dataclass
class QualityScore:
    """质量评估结果"""
    overall_score: float  # 总体评分 (0.0-1.0)
    accuracy_score: float  # 准确性评分
    coherence_score: float  # 连贯性评分
    clarity_score: float  # 清晰度评分
    completeness_score: float  # 完整性评分
    feedback: str  # 详细反馈
    passed: bool  # 是否通过质量门槛
    suggestions: List[str]  # 改进建议

    def to_dict(self) -> Dict[str, Any]:
        return {
            'overall_score': self.overall_score,
            'accuracy_score': self.accuracy_score,
            'coherence_score': self.coherence_score,
            'clarity_score': self.clarity_score,
            'completeness_score': self.completeness_score,
            'feedback': self.feedback,
            'passed': self.passed,
            'suggestions': self.suggestions
        }


@dataclass
class ProviderMetrics:
    """提供商性能指标"""
    provider_name: str
    total_requests: int
    successful_requests: int
    failed_requests: int
    average_response_time: float  # 秒
    total_cost: float  # 美元
    last_used: Optional[str] = None  # ISO格式时间戳


class AIProvider(ABC):
    """AI提供商抽象基类"""

    def __init__(self, **config):
        """
        初始化AI提供商

        Args:
            **config: 提供商特定的配置参数
        """
        self.config = config
        self.provider_name = self.__class__.__name__.lower().replace('provider', '')

    @abstractmethod
    async def parse_document_structure(
        self,
        content: str,
        filename: Optional[str] = None
    ) -> List[DocumentSection]:
        """
        解析文档结构，将文档内容分解为逻辑章节

        Args:
            content: 文档内容
            filename: 文件名（可选，用于上下文）

        Returns:
            List[DocumentSection]: 解析后的文档章节列表

        Raises:
            AIProviderError: 解析失败时抛出
        """
        pass

    @abstractmethod
    async def generate_slide_content(
        self,
        section: DocumentSection,
        context: Optional[Dict[str, Any]] = None
    ) -> SlideContent:
        """
        根据文档章节生成幻灯片内容

        Args:
            section: 文档章节
            context: 额外的上下文信息（如整体文档主题、目标受众等）

        Returns:
            SlideContent: 生成的幻灯片内容

        Raises:
            AIProviderError: 生成失败时抛出
        """
        pass

    @abstractmethod
    async def evaluate_slide_quality(
        self,
        slide_content: SlideContent,
        original_section: DocumentSection,
        quality_threshold: float = 0.8
    ) -> QualityScore:
        """
        评估生成的幻灯片质量

        Args:
            slide_content: 生成的幻灯片内容
            original_section: 原始文档章节
            quality_threshold: 质量阈值

        Returns:
            QualityScore: 质量评估结果

        Raises:
            AIProviderError: 评估失败时抛出
        """
        pass

    @abstractmethod
    async def optimize_slide_content(
        self,
        slide_content: SlideContent,
        quality_feedback: QualityScore,
        original_section: DocumentSection
    ) -> SlideContent:
        """
        基于质量反馈优化幻灯片内容

        Args:
            slide_content: 原始幻灯片内容
            quality_feedback: 质量评估反馈
            original_section: 原始文档章节

        Returns:
            SlideContent: 优化后的幻灯片内容

        Raises:
            AIProviderError: 优化失败时抛出
        """
        pass

    @abstractmethod
    async def generate_speaker_script(
        self,
        slides: List[SlideContent],
        document_context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        生成演讲者讲稿

        Args:
            slides: 幻灯片内容列表
            document_context: 文档上下文信息

        Returns:
            str: 完整的演讲者讲稿

        Raises:
            AIProviderError: 生成失败时抛出
        """
        pass

    @abstractmethod
    async def estimate_cost(
        self,
        operation: ProcessingStage,
        content_length: int
    ) -> float:
        """
        估算操作成本

        Args:
            operation: 操作类型
            content_length: 内容长度（字符数）

        Returns:
            float: 预估成本（美元）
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

    @abstractmethod
    def get_required_config_fields(self) -> List[str]:
        """
        获取必需的配置字段列表

        Returns:
            List[str]: 必需配置字段名称列表
        """
        pass

    async def health_check(self) -> bool:
        """
        健康检查

        Returns:
            bool: 提供商是否健康可用
        """
        try:
            # 默认实现：验证配置
            return self.validate_config()
        except Exception:
            return False


class AIProviderError(Exception):
    """AI提供商异常基类"""

    def __init__(self, message: str, provider_name: str, stage: ProcessingStage = None):
        self.message = message
        self.provider_name = provider_name
        self.stage = stage
        super().__init__(f"[{provider_name}] {message}")


class ConfigurationError(AIProviderError):
    """配置错误"""
    pass


class APIError(AIProviderError):
    """API调用错误"""

    def __init__(self, message: str, provider_name: str, status_code: int = None, stage: ProcessingStage = None):
        self.status_code = status_code
        super().__init__(message, provider_name, stage)


class RateLimitError(AIProviderError):
    """速率限制错误"""

    def __init__(self, message: str, provider_name: str, retry_after: int = None, stage: ProcessingStage = None):
        self.retry_after = retry_after
        super().__init__(message, provider_name, stage)


class QuotaExceededError(AIProviderError):
    """配额超限错误"""
    pass


class ContentFilterError(AIProviderError):
    """内容过滤错误"""
    pass