"""
文档处理任务

处理文档解析、结构分析和初始化相关的异步任务。
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import json
import uuid
import os

from src.core.celery_app import celery_app, create_task_decorator
from src.config.settings import settings
from src.config.logging import worker_logger
from src.factories import AIProviderFactory, AIProviderRouter
from src.interfaces.ai_provider import DocumentSection
from src.schemas import TaskStatus, ProcessingStage


@create_task_decorator(
    name='document.parse_and_analyze',
    queue='document_processing',
    soft_time_limit=settings.document_parse_timeout,
    time_limit=settings.document_parse_timeout + 60
)
def parse_document_task(self, content: str, filename: str, task_params: Dict[str, Any]) -> Dict[str, Any]:
    """
    解析文档内容并进行结构分析

    Args:
        content: 文档内容
        filename: 文件名
        task_params: 任务参数

    Returns:
        Dict[str, Any]: 解析结果，包含文档结构和元数据
    """
    task_id = self.request.id
    worker_logger.info(
        f"📄 开始文档解析任务",
        extra={
            "task_id": task_id,
            "filename": filename,
            "content_length": len(content)
        }
    )

    try:
        # 更新任务状态
        self.update_progress(10, 100, "初始化AI提供商...")

        # 创建AI提供商路由器
        ai_router = AIProviderRouter()

        # 更新进度
        self.update_progress(20, 100, "分析文档结构...")

        # 使用AI提供商解析文档结构
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            sections = loop.run_until_complete(
                ai_router.execute_with_fallback(
                    'parse_document_structure',
                    content,
                    filename
                )
            )
        finally:
            loop.close()

        # 转换为可序列化的格式
        sections_data = []
        for section in sections:
            section_data = {
                'title': section.title,
                'content': section.content,
                'level': section.level,
                'order': section.order,
                'parent_section': section.parent_section,
                'subsections': section.subsections
            }
            sections_data.append(section_data)

        # 更新进度
        self.update_progress(80, 100, f"文档解析完成，共识别 {len(sections_data)} 个章节")

        # 计算文档统计信息
        total_words = len(content.split())
        total_chars = len(content)
        estimated_slides = len(sections_data)
        estimated_duration = estimated_slides * 30  # 每张幻灯片预估30秒

        # 准备结果
        result = {
            'task_id': task_id,
            'filename': filename,
            'sections': sections_data,
            'metadata': {
                'total_sections': len(sections_data),
                'total_words': total_words,
                'total_chars': total_chars,
                'estimated_slides': estimated_slides,
                'estimated_duration_seconds': estimated_duration,
                'ai_provider_used': ai_router.get_current_provider_name(),
                'processed_at': datetime.now().isoformat()
            },
            'task_params': task_params
        }

        # 更新进度到100%
        self.update_progress(100, 100, "文档解析任务完成")

        worker_logger.info(
            f"✅ 文档解析任务完成",
            extra={
                "task_id": task_id,
                "sections_count": len(sections_data),
                "estimated_slides": estimated_slides
            }
        )

        return result

    except Exception as e:
        worker_logger.error(
            f"❌ 文档解析任务失败",
            extra={
                "task_id": task_id,
                "error": str(e),
                "filename": filename
            }
        )
        raise


@create_task_decorator(
    name='document.validate_and_optimize',
    queue='document_processing'
)
def validate_document_structure_task(self, parse_result: Dict[str, Any]) -> Dict[str, Any]:
    """
    验证和优化文档结构

    Args:
        parse_result: 文档解析结果

    Returns:
        Dict[str, Any]: 优化后的文档结构
    """
    task_id = self.request.id
    sections = parse_result['sections']

    worker_logger.info(
        f"🔍 开始文档结构验证",
        extra={
            "task_id": task_id,
            "sections_count": len(sections)
        }
    )

    try:
        self.update_progress(10, 100, "验证章节层级结构...")

        # 验证章节层级关系
        validated_sections = []
        for i, section in enumerate(sections):
            # 验证标题层级的合理性
            if section['level'] < 1:
                section['level'] = 1
            elif section['level'] > 6:
                section['level'] = 6

            # 确保order字段正确
            section['order'] = i

            # 验证内容长度
            if len(section['content'].strip()) < 10:
                worker_logger.warning(
                    f"章节内容过短: {section['title']}",
                    extra={"task_id": task_id}
                )

            validated_sections.append(section)

        self.update_progress(50, 100, "优化章节内容...")

        # 合并过短的章节
        optimized_sections = []
        temp_section = None

        for section in validated_sections:
            content_length = len(section['content'].strip())

            if content_length < 100 and temp_section is not None:
                # 合并到前一个章节
                temp_section['content'] += f"\n\n{section['content']}"
                temp_section['subsections'].extend(section['subsections'])
                worker_logger.info(
                    f"合并章节: {section['title']} -> {temp_section['title']}",
                    extra={"task_id": task_id}
                )
            else:
                if temp_section:
                    optimized_sections.append(temp_section)
                temp_section = section.copy()

        if temp_section:
            optimized_sections.append(temp_section)

        # 重新编号
        for i, section in enumerate(optimized_sections):
            section['order'] = i

        # 更新结果
        parse_result['sections'] = optimized_sections
        parse_result['metadata']['total_sections'] = len(optimized_sections)
        parse_result['metadata']['estimated_slides'] = len(optimized_sections)
        parse_result['metadata']['optimized'] = True
        parse_result['metadata']['optimization_applied'] = [
            "章节层级验证",
            "短章节合并",
            "内容长度检查"
        ]

        self.update_progress(100, 100, f"结构优化完成，最终章节数: {len(optimized_sections)}")

        worker_logger.info(
            f"✅ 文档结构验证完成",
            extra={
                "task_id": task_id,
                "original_sections": len(sections),
                "optimized_sections": len(optimized_sections)
            }
        )

        return parse_result

    except Exception as e:
        worker_logger.error(
            f"❌ 文档结构验证失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise


@create_task_decorator(
    name='document.prepare_generation_tasks',
    queue='document_processing'
)
def prepare_generation_tasks_task(self, validated_result: Dict[str, Any]) -> Dict[str, Any]:
    """
    准备内容生成任务

    Args:
        validated_result: 验证后的文档结构

    Returns:
        Dict[str, Any]: 生成任务准备结果
    """
    task_id = self.request.id
    sections = validated_result['sections']
    task_params = validated_result['task_params']

    worker_logger.info(
        f"🎯 准备内容生成任务",
        extra={
            "task_id": task_id,
            "sections_to_process": len(sections)
        }
    )

    try:
        self.update_progress(10, 100, "分析生成任务需求...")

        # 为每个章节创建生成任务参数
        generation_tasks = []
        for i, section in enumerate(sections):
            task_params_copy = task_params.copy()
            task_params_copy.update({
                'section_index': i,
                'section_data': section,
                'total_sections': len(sections),
                'document_context': {
                    'filename': validated_result['filename'],
                    'total_sections': len(sections),
                    'metadata': validated_result['metadata']
                }
            })

            generation_tasks.append({
                'task_id': str(uuid.uuid4()),
                'section_index': i,
                'section_title': section['title'],
                'task_params': task_params_copy,
                'priority': 10 - section['level'],  # 高级标题优先级更高
                'estimated_duration': min(300, max(60, len(section['content']) // 10))  # 基于内容长度估算
            })

        self.update_progress(50, 100, "计算资源需求...")

        # 计算预估的资源需求
        total_estimated_time = sum(task['estimated_duration'] for task in generation_tasks)
        estimated_cost = len(sections) * 0.02  # 每个章节预估成本

        # 检查资源限制
        if total_estimated_time > settings.total_task_timeout:
            worker_logger.warning(
                f"预估处理时间超过限制: {total_estimated_time}s > {settings.total_task_timeout}s",
                extra={"task_id": task_id}
            )

        if estimated_cost > settings.max_cost_per_task:
            worker_logger.warning(
                f"预估成本超过限制: ${estimated_cost} > ${settings.max_cost_per_task}",
                extra={"task_id": task_id}
            )

        self.update_progress(80, 100, "保存任务配置...")

        # 准备最终结果
        result = {
            'main_task_id': task_id,
            'generation_tasks': generation_tasks,
            'document_data': validated_result,
            'resource_estimation': {
                'total_estimated_time_seconds': total_estimated_time,
                'estimated_cost_usd': estimated_cost,
                'parallel_execution': True,
                'max_concurrent_tasks': min(settings.max_concurrent_tasks, len(generation_tasks))
            },
            'next_stage': 'content_generation',
            'prepared_at': datetime.now().isoformat()
        }

        # 保存任务配置到临时存储（实际项目中可能保存到数据库）
        task_config_path = f"output/tasks/task_{task_id}_config.json"
        os.makedirs(os.path.dirname(task_config_path), exist_ok=True)

        with open(task_config_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        self.update_progress(100, 100, f"任务准备完成，将生成 {len(generation_tasks)} 个幻灯片")

        worker_logger.info(
            f"✅ 内容生成任务准备完成",
            extra={
                "task_id": task_id,
                "generation_tasks": len(generation_tasks),
                "estimated_time": total_estimated_time,
                "estimated_cost": estimated_cost
            }
        )

        return result

    except Exception as e:
        worker_logger.error(
            f"❌ 生成任务准备失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise


# 文档处理工作流主任务
@create_task_decorator(
    name='document.process_workflow',
    queue='document_processing',
    soft_time_limit=settings.total_task_timeout,
    time_limit=settings.total_task_timeout + 60
)
def process_document_workflow(self, content: str, filename: str, task_params: Dict[str, Any]) -> Dict[str, Any]:
    """
    文档处理工作流主任务

    Args:
        content: 文档内容
        filename: 文件名
        task_params: 任务参数

    Returns:
        Dict[str, Any]: 处理结果
    """
    task_id = self.request.id

    worker_logger.info(
        f"🚀 启动文档处理工作流",
        extra={
            "task_id": task_id,
            "filename": filename,
            "workflow_version": "1.0"
        }
    )

    try:
        # 第一步：文档解析
        self.update_progress(10, 100, "开始文档解析...")
        parse_result = parse_document_task.apply_async(
            args=[content, filename, task_params]
        ).get()

        # 第二步：结构验证和优化
        self.update_progress(30, 100, "验证和优化文档结构...")
        validated_result = validate_document_structure_task.apply_async(
            args=[parse_result]
        ).get()

        # 第三步：准备生成任务
        self.update_progress(50, 100, "准备内容生成任务...")
        generation_prep = prepare_generation_tasks_task.apply_async(
            args=[validated_result]
        ).get()

        # 第四步：触发下一阶段任务（内容生成）
        self.update_progress(80, 100, "启动内容生成阶段...")

        # 导入下一阶段的任务（避免循环导入）
        from src.tasks.generation_tasks import start_content_generation_workflow

        # 启动内容生成工作流
        generation_result = start_content_generation_workflow.apply_async(
            args=[generation_prep],
            countdown=5  # 延迟5秒启动
        )

        # 最终结果
        final_result = {
            'stage': 'document_processing_completed',
            'document_analysis': validated_result,
            'generation_preparation': generation_prep,
            'next_task_id': generation_result.id,
            'next_task_queue': 'content_generation',
            'workflow_status': 'proceeding_to_generation',
            'completed_at': datetime.now().isoformat()
        }

        self.update_progress(100, 100, "文档处理工作流完成，已启动内容生成")

        worker_logger.info(
            f"✅ 文档处理工作流完成",
            extra={
                "task_id": task_id,
                "next_task_id": generation_result.id,
                "sections_count": len(validated_result['sections'])
            }
        )

        return final_result

    except Exception as e:
        worker_logger.error(
            f"❌ 文档处理工作流失败",
            extra={
                "task_id": task_id,
                "error": str(e),
                "filename": filename
            }
        )
        raise