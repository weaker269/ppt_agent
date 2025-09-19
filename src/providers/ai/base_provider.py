"""
AI提供商基础实现类

提供通用的AI提供商功能实现，包括成本估算、错误处理等。
"""

import time
import re
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime

from src.interfaces.ai_provider import (
    AIProvider,
    DocumentSection,
    SlideContent,
    QualityScore,
    ProcessingStage,
    AIProviderError,
    APIError,
    RateLimitError,
    ConfigurationError
)
from src.config.logging import worker_logger


class BaseAIProvider(AIProvider):
    """AI提供商基础实现类"""

    def __init__(self, **config):
        super().__init__(**config)
        self.request_count = 0
        self.total_cost = 0.0
        self.last_request_time = None

    def get_provider_info(self) -> Dict[str, Any]:
        """获取提供商基础信息"""
        return {
            'provider_name': self.provider_name,
            'version': '1.0.0',
            'supported_stages': [
                ProcessingStage.DOCUMENT_PARSING.value,
                ProcessingStage.CONTENT_GENERATION.value,
                ProcessingStage.QUALITY_EVALUATION.value,
                ProcessingStage.CONTENT_OPTIMIZATION.value
            ],
            'request_count': self.request_count,
            'total_cost': self.total_cost,
            'last_request_time': self.last_request_time
        }

    def _track_request(self, cost: float = 0.0):
        """跟踪请求统计"""
        self.request_count += 1
        self.total_cost += cost
        self.last_request_time = datetime.now().isoformat()

    def _parse_markdown_structure(self, content: str) -> List[DocumentSection]:
        """
        解析Markdown文档结构

        这是一个基础实现，具体提供商可以重写此方法使用AI来解析
        """
        sections = []
        lines = content.split('\n')
        current_section = None
        current_content = []

        for line in lines:
            # 检测标题
            if line.strip().startswith('#'):
                # 保存前一个章节
                if current_section:
                    current_section.content = '\n'.join(current_content).strip()
                    sections.append(current_section)
                    current_content = []

                # 创建新章节
                level = len(line) - len(line.lstrip('#'))
                title = line.lstrip('#').strip()

                current_section = DocumentSection(
                    title=title,
                    content='',
                    level=level,
                    order=len(sections),
                    parent_section=self._find_parent_section(sections, level),
                    subsections=[]
                )
            else:
                # 添加到当前章节内容
                if line.strip():
                    current_content.append(line)

        # 保存最后一个章节
        if current_section:
            current_section.content = '\n'.join(current_content).strip()
            sections.append(current_section)

        # 如果没有发现任何标题，将整个文档作为一个章节
        if not sections:
            sections.append(DocumentSection(
                title="文档内容",
                content=content.strip(),
                level=1,
                order=0,
                parent_section=None,
                subsections=[]
            ))

        return sections

    def _find_parent_section(self, sections: List[DocumentSection], level: int) -> Optional[str]:
        """查找父级章节"""
        for section in reversed(sections):
            if section.level < level:
                return section.title
        return None

    def _extract_bullet_points(self, content: str, max_points: int = 6) -> List[str]:
        """从内容中提取要点"""
        # 简单的要点提取逻辑，具体提供商应该使用AI来改进
        sentences = re.split(r'[.。!！?？]', content)
        points = []

        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) > 10 and len(sentence) < 200:
                points.append(sentence)
                if len(points) >= max_points:
                    break

        return points

    def _estimate_base_cost(self, stage: ProcessingStage, content_length: int) -> float:
        """基础成本估算"""
        # 基础成本模型，具体提供商应该重写
        base_costs = {
            ProcessingStage.DOCUMENT_PARSING: 0.001,
            ProcessingStage.CONTENT_GENERATION: 0.002,
            ProcessingStage.QUALITY_EVALUATION: 0.001,
            ProcessingStage.CONTENT_OPTIMIZATION: 0.0015,
        }

        base_cost = base_costs.get(stage, 0.001)
        # 基于内容长度调整成本（每1000字符为一个单位）
        length_multiplier = max(1, content_length / 1000)

        return base_cost * length_multiplier

    def _handle_api_error(self, e: Exception, stage: ProcessingStage) -> None:
        """处理API错误"""
        error_message = str(e)

        # 检查是否是速率限制错误
        if 'rate limit' in error_message.lower() or 'quota' in error_message.lower():
            retry_after = self._extract_retry_after(error_message)
            raise RateLimitError(
                f"API速率限制: {error_message}",
                self.provider_name,
                retry_after,
                stage
            )

        # 检查是否是配置错误
        if 'api key' in error_message.lower() or 'unauthorized' in error_message.lower():
            raise ConfigurationError(
                f"API配置错误: {error_message}",
                self.provider_name,
                stage
            )

        # 其他API错误
        raise APIError(
            f"API调用失败: {error_message}",
            self.provider_name,
            None,
            stage
        )

    def _extract_retry_after(self, error_message: str) -> Optional[int]:
        """从错误消息中提取重试等待时间"""
        # 尝试从错误消息中提取数字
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

    async def _retry_with_backoff(self, func, *args, **kwargs):
        """带退避策略的重试机制"""
        max_retries = 3
        base_delay = 1.0

        for attempt in range(max_retries + 1):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                if attempt == max_retries or not self._should_retry(e, attempt):
                    raise

                # 指数退避
                delay = base_delay * (2 ** attempt)
                worker_logger.warning(
                    f"请求失败，{delay}秒后重试 (尝试 {attempt + 1}/{max_retries}): {e}",
                    extra={"provider": self.provider_name}
                )

                await asyncio.sleep(delay)

    def _validate_slide_content(self, slide: SlideContent) -> bool:
        """验证幻灯片内容的基本要求"""
        if not slide.title or len(slide.title.strip()) < 3:
            return False

        if not slide.bullet_points or len(slide.bullet_points) == 0:
            return False

        # 检查要点质量
        for point in slide.bullet_points:
            if len(point.strip()) < 5:
                return False

        return True

    def _calculate_quality_score(
        self,
        slide_content: SlideContent,
        original_section: DocumentSection
    ) -> QualityScore:
        """计算基础质量评分"""
        scores = {}

        # 准确性评分（基于关键词匹配）
        original_words = set(original_section.content.lower().split())
        slide_words = set(' '.join(slide_content.bullet_points).lower().split())
        keyword_overlap = len(original_words & slide_words) / len(original_words) if original_words else 0
        scores['accuracy_score'] = min(1.0, keyword_overlap * 2)

        # 连贯性评分（基于内容结构）
        scores['coherence_score'] = 0.8 if self._validate_slide_content(slide_content) else 0.4

        # 清晰度评分（基于内容长度和复杂度）
        avg_point_length = sum(len(point) for point in slide_content.bullet_points) / len(slide_content.bullet_points)
        scores['clarity_score'] = 1.0 if 20 <= avg_point_length <= 100 else 0.6

        # 完整性评分（基于要点数量）
        point_count = len(slide_content.bullet_points)
        scores['completeness_score'] = min(1.0, point_count / 5) if point_count > 0 else 0.0

        # 总体评分
        overall_score = sum(scores.values()) / len(scores)

        # 生成反馈
        feedback_parts = []
        if scores['accuracy_score'] < 0.7:
            feedback_parts.append("内容与原文相关性不够强")
        if scores['coherence_score'] < 0.7:
            feedback_parts.append("内容结构需要改进")
        if scores['clarity_score'] < 0.7:
            feedback_parts.append("要点表达需要更加清晰")
        if scores['completeness_score'] < 0.7:
            feedback_parts.append("内容覆盖度需要提高")

        feedback = "；".join(feedback_parts) if feedback_parts else "内容质量良好"

        # 生成改进建议
        suggestions = []
        if overall_score < 0.8:
            suggestions.append("重新组织要点结构")
            suggestions.append("增强与原文的关联性")
            suggestions.append("优化表达的简洁性")

        return QualityScore(
            overall_score=overall_score,
            accuracy_score=scores['accuracy_score'],
            coherence_score=scores['coherence_score'],
            clarity_score=scores['clarity_score'],
            completeness_score=scores['completeness_score'],
            feedback=feedback,
            passed=overall_score >= 0.7,  # 默认阈值
            suggestions=suggestions
        )