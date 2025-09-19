"""
幻灯片生成服务

提供幻灯片内容生成、质量评估和优化相关的业务逻辑。
"""

import asyncio
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime

from src.interfaces.ai_provider import DocumentSection, SlideContent, QualityScore
from src.factories.ai_factory import AIProviderRouter
from src.config.logging import worker_logger
from src.config.settings import settings


class SlideService:
    """幻灯片生成服务类"""

    def __init__(self):
        self.ai_router = AIProviderRouter()
        self.quality_threshold = 0.8
        self.max_retry_attempts = 3

    async def generate_slides_from_sections(
        self,
        sections: List[Dict[str, Any]],
        generation_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        从章节生成幻灯片

        Args:
            sections: 文档章节列表
            generation_options: 生成选项

        Returns:
            Dict[str, Any]: 生成结果
        """
        generation_options = generation_options or {}

        try:
            worker_logger.info(
                f"开始生成幻灯片，章节数量: {len(sections)}",
                extra={"sections_count": len(sections)}
            )

            # 转换章节格式
            document_sections = [self._dict_to_section(section) for section in sections]

            # 并行生成所有幻灯片
            slide_tasks = []
            for i, section in enumerate(document_sections):
                context = self._build_generation_context(
                    section, i, len(document_sections), generation_options
                )
                task = self._generate_single_slide_with_quality_control(section, context)
                slide_tasks.append(task)

            # 执行并行生成
            slide_results = await asyncio.gather(*slide_tasks, return_exceptions=True)

            # 处理结果
            successful_slides = []
            failed_slides = []
            total_cost = 0.0

            for i, result in enumerate(slide_results):
                if isinstance(result, Exception):
                    failed_slides.append({
                        'section_index': i,
                        'section_title': document_sections[i].title,
                        'error': str(result)
                    })
                    worker_logger.error(
                        f"幻灯片生成失败: 章节 {i+1}",
                        extra={"section_title": document_sections[i].title, "error": str(result)}
                    )
                else:
                    slide_data = self._slide_content_to_dict(result['slide'])
                    slide_data['quality_info'] = result['quality_info']
                    slide_data['generation_attempts'] = result['attempts']
                    successful_slides.append(slide_data)
                    total_cost += result['cost']

            # 生成演讲者讲稿
            speaker_script = ""
            if successful_slides and generation_options.get('generate_speaker_script', True):
                try:
                    slide_contents = [self._dict_to_slide_content(slide) for slide in successful_slides]
                    document_context = {
                        'filename': generation_options.get('document_filename', ''),
                        'total_slides': len(successful_slides)
                    }
                    speaker_script = await self.ai_router.execute_with_fallback(
                        'generate_speaker_script',
                        slide_contents,
                        document_context
                    )
                except Exception as e:
                    worker_logger.warning(f"演讲者讲稿生成失败: {e}")

            # 计算整体质量评分
            overall_quality = self._calculate_overall_quality(successful_slides)

            result = {
                'slides': successful_slides,
                'failed_slides': failed_slides,
                'speaker_script': speaker_script,
                'generation_summary': {
                    'total_sections': len(sections),
                    'successful_slides': len(successful_slides),
                    'failed_slides': len(failed_slides),
                    'overall_quality_score': overall_quality,
                    'total_cost_usd': round(total_cost, 4),
                    'generated_at': datetime.now().isoformat()
                },
                'generation_options': generation_options
            }

            worker_logger.info(
                f"幻灯片生成完成: {len(successful_slides)}/{len(sections)} 成功",
                extra={
                    "successful_count": len(successful_slides),
                    "total_count": len(sections),
                    "overall_quality": overall_quality,
                    "total_cost": total_cost
                }
            )

            return result

        except Exception as e:
            worker_logger.error(f"幻灯片生成过程失败: {e}")
            raise

    async def optimize_slide_content(
        self,
        slide_data: Dict[str, Any],
        original_section: Dict[str, Any],
        optimization_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        优化幻灯片内容

        Args:
            slide_data: 幻灯片数据
            original_section: 原始章节数据
            optimization_options: 优化选项

        Returns:
            Dict[str, Any]: 优化结果
        """
        optimization_options = optimization_options or {}

        try:
            # 转换数据格式
            slide_content = self._dict_to_slide_content(slide_data)
            section = self._dict_to_section(original_section)

            # 重新评估质量
            quality_score = await self.ai_router.execute_with_fallback(
                'evaluate_slide_quality',
                slide_content,
                section,
                optimization_options.get('quality_threshold', self.quality_threshold)
            )

            # 如果质量不达标，进行优化
            if not quality_score.passed:
                worker_logger.info(
                    f"优化幻灯片: {slide_content.title}",
                    extra={"quality_score": quality_score.overall_score}
                )

                optimized_slide = await self.ai_router.execute_with_fallback(
                    'optimize_slide_content',
                    slide_content,
                    quality_score,
                    section
                )

                # 重新评估优化后的质量
                new_quality_score = await self.ai_router.execute_with_fallback(
                    'evaluate_slide_quality',
                    optimized_slide,
                    section,
                    optimization_options.get('quality_threshold', self.quality_threshold)
                )

                return {
                    'optimized_slide': self._slide_content_to_dict(optimized_slide),
                    'quality_improvement': {
                        'before': self._quality_score_to_dict(quality_score),
                        'after': self._quality_score_to_dict(new_quality_score),
                        'improved': new_quality_score.overall_score > quality_score.overall_score
                    },
                    'optimization_applied': True,
                    'optimized_at': datetime.now().isoformat()
                }
            else:
                return {
                    'optimized_slide': slide_data,
                    'quality_improvement': {
                        'before': self._quality_score_to_dict(quality_score),
                        'after': self._quality_score_to_dict(quality_score),
                        'improved': False
                    },
                    'optimization_applied': False,
                    'message': '幻灯片质量已达标，无需优化'
                }

        except Exception as e:
            worker_logger.error(f"幻灯片优化失败: {e}")
            raise

    async def batch_quality_assessment(
        self,
        slides: List[Dict[str, Any]],
        sections: List[Dict[str, Any]],
        assessment_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        批量质量评估

        Args:
            slides: 幻灯片列表
            sections: 对应的章节列表
            assessment_options: 评估选项

        Returns:
            Dict[str, Any]: 评估结果
        """
        assessment_options = assessment_options or {}

        try:
            worker_logger.info(f"开始批量质量评估: {len(slides)} 张幻灯片")

            # 并行评估所有幻灯片
            assessment_tasks = []
            for slide, section in zip(slides, sections):
                slide_content = self._dict_to_slide_content(slide)
                document_section = self._dict_to_section(section)
                task = self.ai_router.execute_with_fallback(
                    'evaluate_slide_quality',
                    slide_content,
                    document_section,
                    assessment_options.get('quality_threshold', self.quality_threshold)
                )
                assessment_tasks.append(task)

            quality_results = await asyncio.gather(*assessment_tasks, return_exceptions=True)

            # 处理评估结果
            quality_assessments = []
            failed_assessments = []
            total_score = 0.0
            passed_count = 0

            for i, result in enumerate(quality_results):
                if isinstance(result, Exception):
                    failed_assessments.append({
                        'slide_index': i,
                        'slide_title': slides[i].get('title', ''),
                        'error': str(result)
                    })
                else:
                    quality_data = self._quality_score_to_dict(result)
                    quality_data['slide_index'] = i
                    quality_data['slide_title'] = slides[i].get('title', '')
                    quality_assessments.append(quality_data)

                    total_score += result.overall_score
                    if result.passed:
                        passed_count += 1

            # 计算统计信息
            avg_score = total_score / len(quality_assessments) if quality_assessments else 0.0
            pass_rate = passed_count / len(quality_assessments) if quality_assessments else 0.0

            # 分析质量问题
            quality_issues = self._analyze_quality_issues(quality_assessments)

            # 生成改进建议
            improvement_suggestions = self._generate_improvement_suggestions(quality_assessments)

            return {
                'quality_assessments': quality_assessments,
                'failed_assessments': failed_assessments,
                'statistics': {
                    'total_slides': len(slides),
                    'assessed_slides': len(quality_assessments),
                    'failed_assessments': len(failed_assessments),
                    'average_score': round(avg_score, 3),
                    'pass_rate': round(pass_rate, 3),
                    'passed_count': passed_count,
                    'quality_threshold': assessment_options.get('quality_threshold', self.quality_threshold)
                },
                'quality_issues': quality_issues,
                'improvement_suggestions': improvement_suggestions,
                'assessed_at': datetime.now().isoformat()
            }

        except Exception as e:
            worker_logger.error(f"批量质量评估失败: {e}")
            raise

    async def _generate_single_slide_with_quality_control(
        self,
        section: DocumentSection,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        生成单个幻灯片并进行质量控制

        Args:
            section: 文档章节
            context: 生成上下文

        Returns:
            Dict[str, Any]: 生成结果
        """
        attempts = 0
        best_slide = None
        best_quality = None
        total_cost = 0.0

        while attempts < self.max_retry_attempts:
            attempts += 1

            try:
                # 生成幻灯片内容
                slide_content = await self.ai_router.execute_with_fallback(
                    'generate_slide_content',
                    section,
                    context
                )

                # 评估质量
                quality_score = await self.ai_router.execute_with_fallback(
                    'evaluate_slide_quality',
                    slide_content,
                    section,
                    self.quality_threshold
                )

                # 估算成本
                estimated_cost = self._estimate_generation_cost(section, context)
                total_cost += estimated_cost

                # 如果质量达标，直接返回
                if quality_score.passed:
                    worker_logger.info(
                        f"幻灯片生成成功: {slide_content.title} (尝试 {attempts})",
                        extra={
                            "slide_title": slide_content.title,
                            "quality_score": quality_score.overall_score,
                            "attempts": attempts
                        }
                    )
                    return {
                        'slide': slide_content,
                        'quality_info': quality_score,
                        'attempts': attempts,
                        'cost': total_cost
                    }

                # 记录最佳结果
                if best_quality is None or quality_score.overall_score > best_quality.overall_score:
                    best_slide = slide_content
                    best_quality = quality_score

                # 如果未达标且还有重试机会，尝试优化
                if attempts < self.max_retry_attempts:
                    worker_logger.info(
                        f"质量未达标，尝试优化: {slide_content.title} (评分: {quality_score.overall_score})",
                        extra={
                            "slide_title": slide_content.title,
                            "quality_score": quality_score.overall_score,
                            "attempt": attempts
                        }
                    )

                    # 使用质量反馈优化内容
                    optimized_slide = await self.ai_router.execute_with_fallback(
                        'optimize_slide_content',
                        slide_content,
                        quality_score,
                        section
                    )

                    # 重新评估优化后的质量
                    optimized_quality = await self.ai_router.execute_with_fallback(
                        'evaluate_slide_quality',
                        optimized_slide,
                        section,
                        self.quality_threshold
                    )

                    estimated_cost = self._estimate_generation_cost(section, context)
                    total_cost += estimated_cost

                    # 如果优化后质量达标，返回
                    if optimized_quality.passed:
                        worker_logger.info(
                            f"优化后质量达标: {optimized_slide.title}",
                            extra={
                                "slide_title": optimized_slide.title,
                                "quality_score": optimized_quality.overall_score,
                                "attempts": attempts
                            }
                        )
                        return {
                            'slide': optimized_slide,
                            'quality_info': optimized_quality,
                            'attempts': attempts,
                            'cost': total_cost
                        }

                    # 更新最佳结果
                    if optimized_quality.overall_score > best_quality.overall_score:
                        best_slide = optimized_slide
                        best_quality = optimized_quality

            except Exception as e:
                worker_logger.warning(
                    f"幻灯片生成尝试失败: {section.title} (尝试 {attempts})",
                    extra={"section_title": section.title, "attempt": attempts, "error": str(e)}
                )

        # 所有尝试都未达标，返回最佳结果
        worker_logger.warning(
            f"幻灯片质量未达标，返回最佳结果: {best_slide.title if best_slide else section.title}",
            extra={
                "section_title": section.title,
                "best_quality": best_quality.overall_score if best_quality else 0.0,
                "max_attempts": self.max_retry_attempts
            }
        )

        return {
            'slide': best_slide or self._create_fallback_slide(section),
            'quality_info': best_quality or self._create_fallback_quality(),
            'attempts': attempts,
            'cost': total_cost
        }

    def _build_generation_context(
        self,
        section: DocumentSection,
        section_index: int,
        total_sections: int,
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """构建生成上下文"""
        return {
            'document_filename': options.get('document_filename', ''),
            'total_sections': total_sections,
            'current_section_index': section_index,
            'target_audience': options.get('target_audience', 'professional'),
            'presentation_style': options.get('presentation_style', 'informative'),
            'language': options.get('language', 'zh-CN'),
            'slide_template': options.get('slide_template', 'standard'),
            'max_bullet_points': options.get('max_bullet_points', 6),
            'max_title_length': options.get('max_title_length', 50)
        }

    def _calculate_overall_quality(self, slides: List[Dict[str, Any]]) -> float:
        """计算整体质量评分"""
        if not slides:
            return 0.0

        total_score = 0.0
        for slide in slides:
            quality_info = slide.get('quality_info', {})
            if isinstance(quality_info, dict):
                total_score += quality_info.get('overall_score', 0.0)
            else:
                total_score += getattr(quality_info, 'overall_score', 0.0)

        return total_score / len(slides)

    def _analyze_quality_issues(self, quality_assessments: List[Dict[str, Any]]) -> Dict[str, Any]:
        """分析质量问题"""
        issues = {
            'low_accuracy': [],
            'poor_coherence': [],
            'unclear_content': [],
            'incomplete_information': [],
            'overall_low_quality': []
        }

        for assessment in quality_assessments:
            slide_info = {
                'slide_index': assessment['slide_index'],
                'slide_title': assessment['slide_title'],
                'score': assessment.get('overall_score', 0.0)
            }

            # 分析具体问题
            if assessment.get('accuracy_score', 1.0) < 0.7:
                issues['low_accuracy'].append(slide_info)

            if assessment.get('coherence_score', 1.0) < 0.7:
                issues['poor_coherence'].append(slide_info)

            if assessment.get('clarity_score', 1.0) < 0.7:
                issues['unclear_content'].append(slide_info)

            if assessment.get('completeness_score', 1.0) < 0.7:
                issues['incomplete_information'].append(slide_info)

            if assessment.get('overall_score', 1.0) < 0.6:
                issues['overall_low_quality'].append(slide_info)

        return issues

    def _generate_improvement_suggestions(self, quality_assessments: List[Dict[str, Any]]) -> List[str]:
        """生成改进建议"""
        suggestions = []

        # 统计低质量维度
        low_accuracy_count = sum(1 for a in quality_assessments if a.get('accuracy_score', 1.0) < 0.7)
        low_coherence_count = sum(1 for a in quality_assessments if a.get('coherence_score', 1.0) < 0.7)
        low_clarity_count = sum(1 for a in quality_assessments if a.get('clarity_score', 1.0) < 0.7)
        low_completeness_count = sum(1 for a in quality_assessments if a.get('completeness_score', 1.0) < 0.7)

        total_slides = len(quality_assessments)

        if low_accuracy_count > total_slides * 0.3:
            suggestions.append("建议：检查原始文档内容的准确性，确保关键信息正确传达")

        if low_coherence_count > total_slides * 0.3:
            suggestions.append("建议：改善幻灯片之间的逻辑关系，增强整体连贯性")

        if low_clarity_count > total_slides * 0.3:
            suggestions.append("建议：简化表达方式，使用更清晰的语言和结构")

        if low_completeness_count > total_slides * 0.3:
            suggestions.append("建议：确保每张幻灯片包含完整的关键信息")

        if not suggestions:
            suggestions.append("整体质量良好，建议保持当前的生成策略")

        return suggestions

    def _estimate_generation_cost(self, section: DocumentSection, context: Dict[str, Any]) -> float:
        """估算生成成本"""
        # 基于内容长度和复杂度估算成本
        content_length = len(section.content)
        complexity_factor = 1.0

        # 根据上下文调整复杂度
        if context.get('presentation_style') == 'academic':
            complexity_factor *= 1.2
        elif context.get('presentation_style') == 'creative':
            complexity_factor *= 1.3

        # 基础成本计算（每1000字符约0.01美元）
        base_cost = (content_length / 1000) * 0.01 * complexity_factor

        return base_cost

    def _create_fallback_slide(self, section: DocumentSection) -> SlideContent:
        """创建备用幻灯片"""
        # 简单的内容提取作为备用
        content_lines = section.content.split('\n')
        bullet_points = [line.strip() for line in content_lines if line.strip()][:5]

        if not bullet_points:
            bullet_points = ["内容生成失败，请检查原始文档"]

        return SlideContent(
            title=section.title or "幻灯片标题",
            bullet_points=bullet_points,
            speaker_notes=section.content[:200] + "..." if len(section.content) > 200 else section.content,
            slide_number=section.order + 1,
            section_reference=section.title
        )

    def _create_fallback_quality(self) -> QualityScore:
        """创建备用质量评分"""
        return QualityScore(
            overall_score=0.5,
            accuracy_score=0.5,
            coherence_score=0.5,
            clarity_score=0.5,
            completeness_score=0.5,
            feedback="内容生成失败，质量评估不可用",
            passed=False,
            suggestions=["重新生成幻灯片内容"]
        )

    # 数据转换辅助方法
    def _dict_to_section(self, section_dict: Dict[str, Any]) -> DocumentSection:
        """将字典转换为DocumentSection"""
        return DocumentSection(
            title=section_dict.get('title', ''),
            content=section_dict.get('content', ''),
            level=section_dict.get('level', 1),
            order=section_dict.get('order', 0),
            parent_section=section_dict.get('parent_section'),
            subsections=section_dict.get('subsections', [])
        )

    def _dict_to_slide_content(self, slide_dict: Dict[str, Any]) -> SlideContent:
        """将字典转换为SlideContent"""
        return SlideContent(
            title=slide_dict.get('title', ''),
            bullet_points=slide_dict.get('bullet_points', []),
            speaker_notes=slide_dict.get('speaker_notes', ''),
            slide_number=slide_dict.get('slide_number', 1),
            section_reference=slide_dict.get('section_reference', '')
        )

    def _slide_content_to_dict(self, slide_content: SlideContent) -> Dict[str, Any]:
        """将SlideContent转换为字典"""
        return {
            'title': slide_content.title,
            'bullet_points': slide_content.bullet_points,
            'speaker_notes': slide_content.speaker_notes,
            'slide_number': slide_content.slide_number,
            'section_reference': slide_content.section_reference
        }

    def _quality_score_to_dict(self, quality_score: QualityScore) -> Dict[str, Any]:
        """将QualityScore转换为字典"""
        return {
            'overall_score': quality_score.overall_score,
            'accuracy_score': quality_score.accuracy_score,
            'coherence_score': quality_score.coherence_score,
            'clarity_score': quality_score.clarity_score,
            'completeness_score': quality_score.completeness_score,
            'feedback': quality_score.feedback,
            'passed': quality_score.passed,
            'suggestions': quality_score.suggestions
        }