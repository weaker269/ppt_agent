"""
演示文稿API路由

处理文档上传、任务状态查询和文件下载的API端点。
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks, Request
from fastapi.responses import FileResponse, StreamingResponse
from typing import Optional
import os
import aiofiles
from datetime import datetime, timedelta
import uuid

from src.schemas import (
    PresentationRequest,
    PresentationResponse,
    TaskStatusResponse,
    TaskStatus,
    ErrorResponse
)
from src.config.settings import settings, get_settings_dependency
from src.config.logging import api_logger
# from src.tasks.document_tasks import process_presentation_task  # 将在后续任务中实现


router = APIRouter()


# 依赖注入：获取设置
def get_settings() -> settings.__class__:
    return get_settings_dependency()


@router.post(
    "/presentations",
    response_model=PresentationResponse,
    summary="创建演示文稿",
    description="""
    上传文档文件并启动演示文稿生成任务。

    支持的文件格式：
    - .txt - 纯文本文档
    - .md - Markdown文档

    文件大小限制：{max_size}MB

    处理过程：
    1. 文档解析和结构分析
    2. 智能分页和内容提取
    3. 幻灯片内容生成（带质量控制）
    4. 音频旁白生成
    5. 最终HTML文件整合

    预计处理时间：1-5分钟（取决于文档复杂度）
    """.format(max_size=settings.max_file_size_mb)
)
async def create_presentation(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="要转换的文档文件"),
    quality_threshold: Optional[float] = 0.8,
    max_retries: Optional[int] = 3,
    ai_provider: Optional[str] = None,
    tts_provider: Optional[str] = None,
    voice_language: Optional[str] = "zh-CN",
    voice_gender: Optional[str] = "female",
    app_settings: settings.__class__ = Depends(get_settings)
):
    """创建演示文稿转换任务"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    api_logger.info(
        f"📄 收到演示文稿创建请求",
        extra={
            "request_id": request_id,
            "filename": file.filename,
            "content_type": file.content_type,
            "file_size": file.size if hasattr(file, 'size') else 'unknown'
        }
    )

    # 1. 文件验证
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="文件名不能为空"
        )

    # 检查文件扩展名
    file_extension = os.path.splitext(file.filename)[1].lower()
    if file_extension.lstrip('.') not in app_settings.allowed_file_types:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式: {file_extension}。支持的格式: {', '.join(app_settings.allowed_file_types)}"
        )

    # 检查文件大小
    file.file.seek(0, 2)  # 移动到文件末尾
    file_size = file.file.tell()
    file.file.seek(0)  # 重置到文件开头

    if file_size > app_settings.max_file_size_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"文件大小超过限制。最大允许: {app_settings.max_file_size_mb}MB，当前: {file_size / 1024 / 1024:.2f}MB"
        )

    if file_size == 0:
        raise HTTPException(
            status_code=400,
            detail="文件不能为空"
        )

    # 2. 读取文件内容
    try:
        content = await file.read()
        content_str = content.decode('utf-8')

        if len(content_str.strip()) == 0:
            raise HTTPException(
                status_code=400,
                detail="文件内容为空"
            )

    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="文件编码错误，请确保文件为UTF-8编码"
        )
    except Exception as e:
        api_logger.error(f"读取文件失败: {e}", extra={"request_id": request_id})
        raise HTTPException(
            status_code=500,
            detail="读取文件失败"
        )

    # 3. 创建任务
    task_id = str(uuid.uuid4())

    # 构建任务参数
    task_params = {
        "content": content_str,
        "filename": file.filename,
        "task_id": task_id,
        "quality_threshold": quality_threshold,
        "max_retries": max_retries,
        "ai_provider": ai_provider,
        "tts_provider": tts_provider,
        "voice_language": voice_language,
        "voice_gender": voice_gender,
        "request_id": request_id
    }

    # 预估完成时间（基于文档长度的简单估算）
    estimated_minutes = max(2, min(10, len(content_str) // 1000))
    estimated_completion = datetime.now() + timedelta(minutes=estimated_minutes)

    api_logger.info(
        f"🚀 启动演示文稿处理任务",
        extra={
            "request_id": request_id,
            "task_id": task_id,
            "content_length": len(content_str),
            "estimated_minutes": estimated_minutes
        }
    )

    # TODO: 启动Celery任务（将在后续任务中实现）
    # task = process_presentation_task.delay(**task_params)

    # 临时实现：记录任务（后续会被Celery任务替代）
    # 这里可以存储到数据库或缓存中

    return PresentationResponse(
        task_id=task_id,
        status_url=f"/api/v1/presentations/{task_id}/status",
        message="文档上传成功，演示文稿生成任务已启动",
        estimated_completion_time=estimated_completion.isoformat()
    )


@router.get(
    "/presentations/{task_id}/status",
    response_model=TaskStatusResponse,
    summary="查询任务状态",
    description="""
    查询演示文稿生成任务的当前状态和进度。

    任务状态说明：
    - PENDING: 任务已创建，等待处理
    - PROCESSING: 任务正在处理中
    - SUCCESS: 任务已成功完成
    - FAILED: 任务处理失败

    处理阶段说明：
    - document_parsing: 文档解析阶段
    - slide_generation: 幻灯片生成阶段
    - quality_evaluation: 质量评估阶段
    - tts_generation: 音频生成阶段
    - final_integration: 最终整合阶段
    """
)
async def get_task_status(
    task_id: str,
    request: Request,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """查询任务状态"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    api_logger.info(
        f"📊 查询任务状态",
        extra={
            "request_id": request_id,
            "task_id": task_id
        }
    )

    # TODO: 从Celery或数据库中获取任务状态（将在后续任务中实现）
    # task = process_presentation_task.AsyncResult(task_id)

    # 临时实现：返回模拟状态
    # 在实际实现中，这里会查询Celery任务状态或数据库

    # 模拟不同的任务状态响应
    import random
    import time

    # 基于task_id生成确定性的随机状态（用于演示）
    random.seed(hash(task_id) % 2**32)
    status_choice = random.choice([
        TaskStatus.PENDING,
        TaskStatus.PROCESSING,
        TaskStatus.SUCCESS,
        TaskStatus.FAILED
    ])

    current_time = datetime.now()

    if status_choice == TaskStatus.PENDING:
        return TaskStatusResponse(
            task_id=task_id,
            status=TaskStatus.PENDING,
            created_at=current_time,
            updated_at=current_time
        )

    elif status_choice == TaskStatus.PROCESSING:
        from src.schemas.presentation import ProcessingProgress, ProcessingStage

        progress = ProcessingProgress(
            current_stage=ProcessingStage.SLIDE_GENERATION,
            stage_progress=45.0,
            overall_progress=32.0,
            estimated_remaining="2分30秒",
            current_operation="正在生成第3页幻灯片..."
        )

        return TaskStatusResponse(
            task_id=task_id,
            status=TaskStatus.PROCESSING,
            created_at=current_time - timedelta(minutes=2),
            updated_at=current_time,
            progress=progress
        )

    elif status_choice == TaskStatus.SUCCESS:
        from src.schemas.presentation import TaskResult

        result = TaskResult(
            presentation_filename=f"presentation_{task_id[:8]}.html",
            file_size=2048576,  # 2MB
            slides_count=8,
            audio_duration=180.5,  # 3分钟
            processing_time=245.2,  # 4分钟
            quality_metrics={
                "average_quality_score": 0.85,
                "slides_passed_first_attempt": 6,
                "total_retries": 3
            },
            cost_breakdown={
                "ai_processing": 0.12,
                "tts_generation": 0.08
            },
            total_cost=0.20
        )

        return TaskStatusResponse(
            task_id=task_id,
            status=TaskStatus.SUCCESS,
            created_at=current_time - timedelta(minutes=5),
            updated_at=current_time,
            result=result,
            download_url=f"/api/v1/presentations/{task_id}/download"
        )

    else:  # FAILED
        return TaskStatusResponse(
            task_id=task_id,
            status=TaskStatus.FAILED,
            created_at=current_time - timedelta(minutes=3),
            updated_at=current_time,
            error="AI提供商API调用失败",
            error_code="AI_API_ERROR"
        )


@router.get(
    "/presentations/{task_id}/download",
    summary="下载演示文稿",
    description="""
    下载生成的演示文稿文件。

    返回的HTML文件包含：
    - 完整的幻灯片内容
    - 内嵌的CSS样式
    - 音频播放器
    - 音频文件（Base64编码内嵌）

    文件可以直接在浏览器中打开，无需额外依赖。
    """
)
async def download_presentation(
    task_id: str,
    request: Request,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """下载演示文稿文件"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    api_logger.info(
        f"⬇️ 下载演示文稿请求",
        extra={
            "request_id": request_id,
            "task_id": task_id
        }
    )

    # TODO: 实际实现中需要：
    # 1. 验证任务是否存在且已完成
    # 2. 从存储中获取生成的文件
    # 3. 返回文件下载响应

    # 临时实现：检查任务状态
    # 在实际实现中，这里会查询数据库或文件系统

    # 模拟文件不存在的情况
    import random
    random.seed(hash(task_id) % 2**32)

    if random.choice([True, False]):
        raise HTTPException(
            status_code=404,
            detail="演示文稿文件未找到。请确认任务已成功完成。"
        )

    # 模拟返回文件下载
    # 在实际实现中，这里会返回实际生成的HTML文件
    file_path = f"output/presentation_{task_id[:8]}.html"
    filename = f"presentation_{task_id[:8]}.html"

    # 检查文件是否存在
    if not os.path.exists(file_path):
        # 创建一个临时的示例文件用于演示
        os.makedirs("output", exist_ok=True)
        sample_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>演示文稿 - {task_id[:8]}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 0; padding: 20px; }}
        .slide {{ border: 1px solid #ccc; margin: 20px 0; padding: 20px; }}
        h1 {{ color: #333; }}
        ul {{ padding-left: 20px; }}
        .audio-player {{ margin: 20px 0; }}
    </style>
</head>
<body>
    <h1>PPT-Agent 生成的演示文稿</h1>
    <p>任务ID: {task_id}</p>

    <div class="slide">
        <h2>幻灯片 1: 欢迎</h2>
        <ul>
            <li>这是一个示例演示文稿</li>
            <li>由PPT-Agent自动生成</li>
            <li>包含智能内容提取和音频旁白</li>
        </ul>
    </div>

    <div class="slide">
        <h2>幻灯片 2: 功能特色</h2>
        <ul>
            <li>AI驱动的文档分析</li>
            <li>质量控制循环</li>
            <li>多提供商支持</li>
        </ul>
    </div>

    <div class="audio-player">
        <h3>音频旁白</h3>
        <p>在实际实现中，这里会包含生成的音频文件和播放器控件。</p>
        <!-- 实际实现中会有: <audio controls><source src="data:audio/mp3;base64,..."></audio> -->
    </div>

    <footer>
        <p>由PPT-Agent生成 | 生成时间: {datetime.now().isoformat()}</p>
    </footer>
</body>
</html>
        """

        async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
            await f.write(sample_content)

    api_logger.info(
        f"📄 返回演示文稿文件",
        extra={
            "request_id": request_id,
            "task_id": task_id,
            "filename": filename
        }
    )

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type="text/html",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "X-Task-ID": task_id
        }
    )


@router.delete(
    "/presentations/{task_id}",
    summary="取消或删除任务",
    description="""
    取消正在处理的任务或删除已完成的任务结果。

    - 对于正在处理的任务：尝试取消任务执行
    - 对于已完成的任务：删除生成的文件和相关数据
    """
)
async def delete_task(
    task_id: str,
    request: Request,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """删除或取消任务"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    api_logger.info(
        f"🗑️ 删除任务请求",
        extra={
            "request_id": request_id,
            "task_id": task_id
        }
    )

    # TODO: 实际实现中需要：
    # 1. 查询任务状态
    # 2. 如果任务正在运行，尝试取消
    # 3. 删除生成的文件和数据库记录

    # 临时实现
    return {"message": f"任务 {task_id} 删除请求已处理"}


# 调试和管理端点（仅在开发环境下可用）
if settings.debug:
    @router.get(
        "/presentations",
        summary="列出所有任务（调试用）",
        description="列出所有演示文稿生成任务的状态，仅在开发环境下可用。"
    )
    async def list_all_tasks(
        request: Request,
        limit: int = 50,
        offset: int = 0
    ):
        """列出所有任务（调试用）"""
        request_id = getattr(request.state, 'request_id', 'unknown')

        api_logger.info(
            f"📋 列出所有任务（调试）",
            extra={
                "request_id": request_id,
                "limit": limit,
                "offset": offset
            }
        )

        # TODO: 从数据库中查询任务列表
        return {
            "message": "任务列表功能将在数据库集成后实现",
            "limit": limit,
            "offset": offset
        }