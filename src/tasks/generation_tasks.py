"""
内容生成任务

处理幻灯片内容生成、质量评估和优化相关的异步任务。
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime
import json
import os
from celery import group, chord

from src.core.celery_app import celery_app, create_task_decorator
from src.config.settings import settings
from src.config.logging import worker_logger
from src.factories import AIProviderFactory, AIProviderRouter, TTSProviderFactory, TTSProviderRouter
from src.interfaces.ai_provider import DocumentSection, SlideContent, QualityScore
from src.interfaces.tts_provider import VoiceConfig, AudioSettings, AudioResult


@create_task_decorator(
    name='generation.create_slide',
    queue='content_generation',
    soft_time_limit=settings.slide_generation_timeout,
    time_limit=settings.slide_generation_timeout + 60
)
def generate_single_slide_task(self, section_data: Dict[str, Any], task_params: Dict[str, Any]) -> Dict[str, Any]:
    """
    生成单个幻灯片内容

    Args:
        section_data: 章节数据
        task_params: 任务参数

    Returns:
        Dict[str, Any]: 生成的幻灯片内容
    """
    task_id = self.request.id
    section_index = task_params['section_index']
    section_title = section_data['title']

    worker_logger.info(
        f"🎨 开始生成幻灯片",
        extra={
            "task_id": task_id,
            "section_index": section_index,
            "section_title": section_title
        }
    )

    try:
        # 创建AI路由器
        ai_router = AIProviderRouter()

        # 转换为DocumentSection对象
        section = DocumentSection(
            title=section_data['title'],
            content=section_data['content'],
            level=section_data['level'],
            order=section_data['order'],
            parent_section=section_data.get('parent_section'),
            subsections=section_data.get('subsections', [])
        )

        # 准备上下文信息
        context = {
            'document_filename': task_params['document_context']['filename'],
            'total_sections': task_params['document_context']['total_sections'],
            'current_section_index': section_index,
            'quality_threshold': task_params.get('quality_threshold', 0.8),
            'target_audience': 'professional',  # 可以从task_params中获取
            'presentation_style': 'informative'  # 可以从task_params中获取
        }

        # 质量控制循环
        max_retries = task_params.get('max_retries', 3)
        attempt = 0
        best_slide = None
        best_score = 0.0

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            while attempt < max_retries:
                attempt += 1
                self.update_progress(
                    20 + (attempt - 1) * 20, 100,
                    f"第{attempt}次生成尝试..."
                )

                try:
                    # 生成幻灯片内容
                    slide_content = loop.run_until_complete(
                        ai_router.execute_with_fallback(
                            'generate_slide_content',
                            section,
                            context
                        )
                    )

                    # 质量评估
                    quality_score = loop.run_until_complete(
                        ai_router.execute_with_fallback(
                            'evaluate_slide_quality',
                            slide_content,
                            section,
                            task_params.get('quality_threshold', 0.8)
                        )
                    )

                    worker_logger.info(
                        f"第{attempt}次生成完成，质量评分: {quality_score.overall_score:.2f}",
                        extra={
                            "task_id": task_id,
                            "attempt": attempt,
                            "quality_score": quality_score.overall_score,
                            "passed": quality_score.passed
                        }
                    )

                    # 记录最佳结果
                    if quality_score.overall_score > best_score:
                        best_slide = slide_content
                        best_score = quality_score.overall_score

                    # 如果质量合格，直接返回
                    if quality_score.passed:
                        self.update_progress(80, 100, f"质量检查通过，评分: {quality_score.overall_score:.2f}")
                        break

                    # 如果不是最后一次尝试，进行优化
                    if attempt < max_retries:
                        self.update_progress(
                            20 + attempt * 20, 100,
                            f"质量不达标，进行优化..."
                        )

                        # 基于反馈优化内容
                        slide_content = loop.run_until_complete(
                            ai_router.execute_with_fallback(
                                'optimize_slide_content',
                                slide_content,
                                quality_score,
                                section
                            )
                        )

                        # 更新最佳结果
                        if slide_content:
                            best_slide = slide_content

                except Exception as e:
                    worker_logger.warning(
                        f"第{attempt}次生成失败: {e}",
                        extra={"task_id": task_id, "attempt": attempt}
                    )
                    if attempt == max_retries:
                        raise

        finally:
            loop.close()

        # 使用最佳结果
        if not best_slide:
            raise Exception("无法生成有效的幻灯片内容")

        # 准备返回结果
        slide_data = {
            'slide_number': section_index + 1,
            'title': best_slide.title,
            'bullet_points': best_slide.bullet_points,
            'speaker_notes': best_slide.speaker_notes,
            'section_reference': best_slide.section_reference,
            'quality_score': best_score,
            'generation_attempts': attempt,
            'ai_provider_used': ai_router.get_current_provider_name(),
            'generated_at': datetime.now().isoformat()
        }

        self.update_progress(100, 100, f"幻灯片生成完成，质量评分: {best_score:.2f}")

        worker_logger.info(
            f"✅ 幻灯片生成完成",
            extra={
                "task_id": task_id,
                "section_index": section_index,
                "quality_score": best_score,
                "attempts": attempt
            }
        )

        return slide_data

    except Exception as e:
        worker_logger.error(
            f"❌ 幻灯片生成失败",
            extra={
                "task_id": task_id,
                "section_index": section_index,
                "error": str(e)
            }
        )
        raise


@create_task_decorator(
    name='generation.generate_speaker_script',
    queue='content_generation',
    soft_time_limit=300
)
def generate_speaker_script_task(self, slides_data: List[Dict[str, Any]], document_context: Dict[str, Any]) -> str:
    """
    生成演讲者讲稿

    Args:
        slides_data: 幻灯片数据列表
        document_context: 文档上下文

    Returns:
        str: 演讲者讲稿
    """
    task_id = self.request.id

    worker_logger.info(
        f"📝 开始生成演讲者讲稿",
        extra={
            "task_id": task_id,
            "slides_count": len(slides_data)
        }
    )

    try:
        self.update_progress(10, 100, "初始化AI提供商...")

        # 创建AI路由器
        ai_router = AIProviderRouter()

        # 转换幻灯片数据为SlideContent对象
        slides = []
        for slide_data in slides_data:
            slide = SlideContent(
                title=slide_data['title'],
                bullet_points=slide_data['bullet_points'],
                speaker_notes=slide_data['speaker_notes'],
                slide_number=slide_data['slide_number'],
                section_reference=slide_data['section_reference']
            )
            slides.append(slide)

        self.update_progress(30, 100, "生成讲稿内容...")

        # 生成讲稿
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            speaker_script = loop.run_until_complete(
                ai_router.execute_with_fallback(
                    'generate_speaker_script',
                    slides,
                    document_context
                )
            )
        finally:
            loop.close()

        self.update_progress(80, 100, "优化讲稿结构...")

        # 添加时间标记和过渡词
        enhanced_script = self._enhance_speaker_script(speaker_script, slides_data)

        self.update_progress(100, 100, "演讲者讲稿生成完成")

        worker_logger.info(
            f"✅ 演讲者讲稿生成完成",
            extra={
                "task_id": task_id,
                "script_length": len(enhanced_script),
                "slides_count": len(slides_data)
            }
        )

        return enhanced_script

    except Exception as e:
        worker_logger.error(
            f"❌ 演讲者讲稿生成失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise

    def _enhance_speaker_script(self, script: str, slides_data: List[Dict[str, Any]]) -> str:
        """增强演讲者讲稿，添加时间标记和过渡词"""
        enhanced_lines = []
        enhanced_lines.append("# PPT-Agent 生成的演讲者讲稿\n")
        enhanced_lines.append(f"## 演示文稿包含 {len(slides_data)} 张幻灯片\n")
        enhanced_lines.append("---\n")

        # 分割原始讲稿按幻灯片
        script_parts = script.split('\n\n')

        for i, (part, slide_data) in enumerate(zip(script_parts, slides_data)):
            if part.strip():
                enhanced_lines.append(f"### 幻灯片 {i+1}: {slide_data['title']}\n")
                enhanced_lines.append(f"**[预计用时: 30-45秒]**\n")
                enhanced_lines.append(part.strip() + "\n")

                if i < len(slides_data) - 1:
                    enhanced_lines.append("**[过渡到下一张幻灯片]**\n")
                enhanced_lines.append("---\n")

        enhanced_lines.append("### 结束语\n")
        enhanced_lines.append("感谢大家的聆听。如有任何问题，欢迎提问。\n")

        return '\n'.join(enhanced_lines)


@create_task_decorator(
    name='generation.content_workflow',
    queue='content_generation'
)
def start_content_generation_workflow(self, generation_prep: Dict[str, Any]) -> Dict[str, Any]:
    """
    启动内容生成工作流

    Args:
        generation_prep: 生成任务准备结果

    Returns:
        Dict[str, Any]: 生成结果
    """
    task_id = self.request.id
    generation_tasks = generation_prep['generation_tasks']
    document_data = generation_prep['document_data']

    worker_logger.info(
        f"🎬 启动内容生成工作流",
        extra={
            "task_id": task_id,
            "slides_to_generate": len(generation_tasks),
            "parallel_execution": generation_prep['resource_estimation']['parallel_execution']
        }
    )

    try:
        self.update_progress(10, 100, "准备并行生成任务...")

        # 创建并行任务组
        slide_generation_jobs = []
        for gen_task in generation_tasks:
            job = generate_single_slide_task.s(
                gen_task['task_params']['section_data'],
                gen_task['task_params']
            )
            slide_generation_jobs.append(job)

        self.update_progress(20, 100, f"启动 {len(slide_generation_jobs)} 个并行生成任务...")

        # 执行并行生成
        job_group = group(slide_generation_jobs)
        result = job_group.apply_async()

        # 等待所有任务完成
        slides_results = result.get()

        self.update_progress(70, 100, "所有幻灯片生成完成，开始生成讲稿...")

        # 按顺序排序幻灯片
        slides_results.sort(key=lambda x: x['slide_number'])

        # 生成演讲者讲稿
        speaker_script = generate_speaker_script_task.apply_async(
            args=[slides_results, document_data['metadata']]
        ).get()

        self.update_progress(90, 100, "准备最终结果...")

        # 计算统计信息
        total_quality_score = sum(slide['quality_score'] for slide in slides_results) / len(slides_results)
        total_attempts = sum(slide['generation_attempts'] for slide in slides_results)

        # 准备最终结果
        final_result = {
            'stage': 'content_generation_completed',
            'slides': slides_results,
            'speaker_script': speaker_script,
            'statistics': {
                'total_slides': len(slides_results),
                'average_quality_score': total_quality_score,
                'total_generation_attempts': total_attempts,
                'slides_passed_first_attempt': sum(1 for slide in slides_results if slide['generation_attempts'] == 1)
            },
            'document_data': document_data,
            'next_stage': 'tts_generation',
            'completed_at': datetime.now().isoformat()
        }

        # 保存中间结果
        result_path = f"output/tasks/generation_result_{task_id}.json"
        os.makedirs(os.path.dirname(result_path), exist_ok=True)

        with open(result_path, 'w', encoding='utf-8') as f:
            json.dump(final_result, f, ensure_ascii=False, indent=2)

        self.update_progress(100, 100, f"内容生成完成，平均质量评分: {total_quality_score:.2f}")

        worker_logger.info(
            f"✅ 内容生成工作流完成",
            extra={
                "task_id": task_id,
                "slides_generated": len(slides_results),
                "average_quality": total_quality_score,
                "next_stage": "tts_generation"
            }
        )

        # 触发下一阶段（TTS生成和最终整合）
        from src.tasks.integration_tasks import start_final_integration_workflow

        integration_result = start_final_integration_workflow.apply_async(
            args=[final_result],
            countdown=5  # 延迟5秒启动
        )

        final_result['next_task_id'] = integration_result.id
        return final_result

    except Exception as e:
        worker_logger.error(
            f"❌ 内容生成工作流失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise


# 任务重试和恢复机制
@create_task_decorator(
    name='generation.retry_failed_slide',
    queue='content_generation'
)
def retry_failed_slide_task(self, failed_task_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    重试失败的幻灯片生成任务

    Args:
        failed_task_data: 失败任务的数据

    Returns:
        Dict[str, Any]: 重试结果
    """
    task_id = self.request.id

    worker_logger.info(
        f"🔄 重试失败的幻灯片生成",
        extra={
            "task_id": task_id,
            "original_task": failed_task_data.get('original_task_id')
        }
    )

    try:
        # 使用不同的AI提供商重试
        ai_router = AIProviderRouter()
        ai_router.reset_failed_providers()  # 重置失败状态

        # 重新执行生成任务
        return generate_single_slide_task.apply_async(
            args=[
                failed_task_data['section_data'],
                failed_task_data['task_params']
            ]
        ).get()

    except Exception as e:
        worker_logger.error(
            f"❌ 幻灯片重试失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise