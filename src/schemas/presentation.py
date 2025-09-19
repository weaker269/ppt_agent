"""
演示文稿相关的数据模型

定义API请求和响应的数据结构。
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, validator
from datetime import datetime
from enum import Enum


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"


class ProcessingStage(str, Enum):
    """处理阶段枚举"""
    DOCUMENT_PARSING = "document_parsing"
    SLIDE_GENERATION = "slide_generation"
    QUALITY_EVALUATION = "quality_evaluation"
    TTS_GENERATION = "tts_generation"
    FINAL_INTEGRATION = "final_integration"


class PresentationRequest(BaseModel):
    """演示文稿创建请求"""

    # 可选的处理参数
    quality_threshold: Optional[float] = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="质量阈值，0.0-1.0之间"
    )
    max_retries: Optional[int] = Field(
        default=3,
        ge=1,
        le=10,
        description="最大重试次数"
    )
    ai_provider: Optional[str] = Field(
        default=None,
        description="指定AI提供商，如果为空则使用默认提供商"
    )
    tts_provider: Optional[str] = Field(
        default=None,
        description="指定TTS提供商，如果为空则使用默认提供商"
    )
    voice_language: Optional[str] = Field(
        default="zh-CN",
        description="语音语言代码"
    )
    voice_gender: Optional[str] = Field(
        default="female",
        description="语音性别偏好"
    )

    @validator('quality_threshold')
    def validate_quality_threshold(cls, v):
        if not 0.0 <= v <= 1.0:
            raise ValueError('质量阈值必须在0.0-1.0之间')
        return v


class PresentationResponse(BaseModel):
    """演示文稿创建响应"""

    task_id: str = Field(description="任务ID")
    status_url: str = Field(description="状态查询URL")
    message: str = Field(description="响应消息")
    estimated_completion_time: Optional[str] = Field(
        default=None,
        description="预估完成时间（ISO格式）"
    )


class SlideInfo(BaseModel):
    """幻灯片信息"""

    slide_number: int = Field(description="幻灯片编号")
    title: str = Field(description="幻灯片标题")
    bullet_points: List[str] = Field(description="要点列表")
    speaker_notes: str = Field(description="演讲者备注")
    quality_score: Optional[float] = Field(default=None, description="质量评分")


class ProcessingProgress(BaseModel):
    """处理进度信息"""

    current_stage: ProcessingStage = Field(description="当前处理阶段")
    stage_progress: float = Field(
        ge=0.0,
        le=100.0,
        description="当前阶段进度百分比"
    )
    overall_progress: float = Field(
        ge=0.0,
        le=100.0,
        description="整体进度百分比"
    )
    estimated_remaining: Optional[str] = Field(
        default=None,
        description="预估剩余时间"
    )
    current_operation: Optional[str] = Field(
        default=None,
        description="当前操作描述"
    )


class TaskResult(BaseModel):
    """任务结果"""

    presentation_filename: str = Field(description="生成的演示文稿文件名")
    file_size: int = Field(description="文件大小（字节）")
    slides_count: int = Field(description="幻灯片总数")
    audio_duration: Optional[float] = Field(default=None, description="音频时长（秒）")
    processing_time: float = Field(description="处理时间（秒）")
    quality_metrics: Optional[Dict[str, Any]] = Field(
        default=None,
        description="质量指标"
    )
    cost_breakdown: Optional[Dict[str, float]] = Field(
        default=None,
        description="成本明细"
    )
    total_cost: Optional[float] = Field(default=None, description="总成本（美元）")


class TaskStatusResponse(BaseModel):
    """任务状态响应"""

    task_id: str = Field(description="任务ID")
    status: TaskStatus = Field(description="任务状态")
    created_at: datetime = Field(description="任务创建时间")
    updated_at: datetime = Field(description="任务更新时间")

    # 进度信息（处理中时提供）
    progress: Optional[ProcessingProgress] = Field(
        default=None,
        description="处理进度信息"
    )

    # 结果信息（成功时提供）
    result: Optional[TaskResult] = Field(
        default=None,
        description="任务结果"
    )

    # 错误信息（失败时提供）
    error: Optional[str] = Field(
        default=None,
        description="错误信息"
    )
    error_code: Optional[str] = Field(
        default=None,
        description="错误代码"
    )

    # 下载链接（成功时提供）
    download_url: Optional[str] = Field(
        default=None,
        description="下载链接"
    )

    # 预览信息（可选）
    slides_preview: Optional[List[SlideInfo]] = Field(
        default=None,
        description="幻灯片预览"
    )


class HealthCheckResponse(BaseModel):
    """健康检查响应"""

    status: str = Field(description="服务状态")
    timestamp: datetime = Field(description="检查时间")
    version: str = Field(description="应用版本")

    # 组件健康状态
    components: Dict[str, Any] = Field(description="组件健康状态")

    # 提供商状态
    ai_providers: Dict[str, bool] = Field(description="AI提供商状态")
    tts_providers: Dict[str, bool] = Field(description="TTS提供商状态")


class ErrorResponse(BaseModel):
    """错误响应"""

    error: str = Field(description="错误信息")
    error_code: str = Field(description="错误代码")
    details: Optional[Dict[str, Any]] = Field(default=None, description="错误详情")
    timestamp: datetime = Field(description="错误发生时间")
    request_id: Optional[str] = Field(default=None, description="请求ID")


class ProvidersStatusResponse(BaseModel):
    """提供商状态响应"""

    ai_providers: Dict[str, Any] = Field(description="AI提供商详细信息")
    tts_providers: Dict[str, Any] = Field(description="TTS提供商详细信息")
    timestamp: datetime = Field(description="查询时间")


class MetricsResponse(BaseModel):
    """指标响应"""

    total_tasks: int = Field(description="总任务数")
    completed_tasks: int = Field(description="已完成任务数")
    failed_tasks: int = Field(description="失败任务数")
    average_processing_time: float = Field(description="平均处理时间（秒）")
    total_cost: float = Field(description="总成本（美元）")

    # 提供商使用统计
    ai_provider_usage: Dict[str, int] = Field(description="AI提供商使用统计")
    tts_provider_usage: Dict[str, int] = Field(description="TTS提供商使用统计")

    # 时间范围
    period_start: datetime = Field(description="统计开始时间")
    period_end: datetime = Field(description="统计结束时间")