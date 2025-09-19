"""
健康检查API路由

提供系统健康状态、提供商状态和性能指标的查询接口。
"""

from fastapi import APIRouter, Depends, Request
from typing import Dict, Any
from datetime import datetime
import asyncio
import psutil
import time

from src.schemas import HealthCheckResponse, ProvidersStatusResponse, MetricsResponse
from src.config.settings import settings, get_settings_dependency
from src.config.logging import api_logger
from src.factories import AIProviderFactory, TTSProviderFactory


router = APIRouter()


# 依赖注入：获取设置
def get_settings() -> settings.__class__:
    return get_settings_dependency()


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="系统健康检查",
    description="""
    检查系统整体健康状态，包括：

    - 应用基本信息
    - 系统资源使用情况
    - 数据库连接状态
    - 缓存服务状态
    - AI和TTS提供商状态

    返回的状态值：
    - healthy: 所有组件正常
    - degraded: 部分组件异常但服务可用
    - unhealthy: 关键组件异常，服务不可用
    """
)
async def health_check(
    request: Request,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """系统健康检查"""

    request_id = getattr(request.state, 'request_id', 'unknown')
    start_time = time.time()

    api_logger.info(
        f"🏥 系统健康检查",
        extra={"request_id": request_id}
    )

    # 收集组件健康状态
    components = {}
    overall_status = "healthy"

    # 1. 基本系统信息
    try:
        # CPU和内存使用率
        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')

        components["system"] = {
            "status": "healthy",
            "cpu_percent": cpu_percent,
            "memory_percent": memory.percent,
            "disk_percent": disk.percent,
            "available_memory_gb": round(memory.available / (1024**3), 2),
            "available_disk_gb": round(disk.free / (1024**3), 2)
        }

        # 系统负载检查
        if cpu_percent > 90 or memory.percent > 90 or disk.percent > 90:
            components["system"]["status"] = "degraded"
            overall_status = "degraded"

    except Exception as e:
        components["system"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_status = "unhealthy"

    # 2. 数据库连接检查（TODO: 实际实现）
    try:
        # TODO: 实际检查PostgreSQL连接
        # from src.core.database import check_database_connection
        # db_healthy = await check_database_connection()

        # 临时模拟
        db_healthy = True
        components["database"] = {
            "status": "healthy" if db_healthy else "unhealthy",
            "type": "postgresql",
            "url": app_settings.database_url.split('@')[1] if '@' in app_settings.database_url else "configured"
        }

        if not db_healthy:
            overall_status = "unhealthy"

    except Exception as e:
        components["database"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_status = "unhealthy"

    # 3. Redis/缓存连接检查（TODO: 实际实现）
    try:
        # TODO: 实际检查Redis连接
        # import redis
        # redis_client = redis.from_url(app_settings.redis_url)
        # redis_healthy = redis_client.ping()

        # 临时模拟
        redis_healthy = True
        components["cache"] = {
            "status": "healthy" if redis_healthy else "unhealthy",
            "type": "redis",
            "url": app_settings.redis_url
        }

        if not redis_healthy:
            overall_status = "degraded"  # Redis故障不会完全阻止服务

    except Exception as e:
        components["cache"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_status = "degraded"

    # 4. Celery任务队列检查（TODO: 实际实现）
    try:
        # TODO: 检查Celery worker状态
        # from src.core.celery_app import celery_app
        # worker_stats = celery_app.control.inspect().stats()

        # 临时模拟
        components["task_queue"] = {
            "status": "healthy",
            "type": "celery",
            "workers_active": 2,  # 模拟数据
            "pending_tasks": 0
        }

    except Exception as e:
        components["task_queue"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_status = "degraded"

    # 5. 检查AI和TTS提供商
    try:
        ai_health = await AIProviderFactory.health_check_all()
        tts_health = await TTSProviderFactory.health_check_all()

        healthy_ai_count = sum(1 for status in ai_health.values() if status)
        healthy_tts_count = sum(1 for status in tts_health.values() if status)

        components["providers"] = {
            "status": "healthy" if healthy_ai_count > 0 and healthy_tts_count > 0 else "degraded",
            "ai_providers_healthy": healthy_ai_count,
            "ai_providers_total": len(ai_health),
            "tts_providers_healthy": healthy_tts_count,
            "tts_providers_total": len(tts_health)
        }

        if healthy_ai_count == 0 or healthy_tts_count == 0:
            overall_status = "unhealthy"
        elif healthy_ai_count < len(ai_health) or healthy_tts_count < len(tts_health):
            if overall_status == "healthy":
                overall_status = "degraded"

    except Exception as e:
        components["providers"] = {
            "status": "unhealthy",
            "error": str(e)
        }
        overall_status = "unhealthy"
        ai_health = {}
        tts_health = {}

    # 计算检查耗时
    check_duration = time.time() - start_time

    api_logger.info(
        f"✅ 健康检查完成",
        extra={
            "request_id": request_id,
            "status": overall_status,
            "duration": f"{check_duration:.3f}s"
        }
    )

    return HealthCheckResponse(
        status=overall_status,
        timestamp=datetime.now(),
        version=app_settings.app_version,
        components=components,
        ai_providers=ai_health,
        tts_providers=tts_health
    )


@router.get(
    "/providers",
    response_model=ProvidersStatusResponse,
    summary="提供商状态查询",
    description="""
    获取所有AI和TTS提供商的详细状态信息，包括：

    - 提供商健康状态
    - 配置有效性
    - 支持的功能
    - 性能指标
    - 可用的语音/模型列表
    """
)
async def get_providers_status(
    request: Request,
    refresh: bool = False,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """获取提供商状态"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    api_logger.info(
        f"🔍 查询提供商状态",
        extra={
            "request_id": request_id,
            "refresh": refresh
        }
    )

    # 如果需要刷新，重新检查所有提供商
    if refresh:
        await AIProviderFactory.health_check_all()
        await TTSProviderFactory.health_check_all()
        await TTSProviderFactory.load_all_voices()

    # 获取AI提供商信息
    ai_providers_info = AIProviderFactory.get_provider_info_all()

    # 获取TTS提供商信息
    tts_providers_info = TTSProviderFactory.get_provider_info_all()

    return ProvidersStatusResponse(
        ai_providers=ai_providers_info,
        tts_providers=tts_providers_info,
        timestamp=datetime.now()
    )


@router.get(
    "/metrics",
    response_model=MetricsResponse,
    summary="系统性能指标",
    description="""
    获取系统性能和使用统计信息，包括：

    - 任务处理统计
    - 提供商使用统计
    - 成本统计
    - 性能指标

    注意：此端点可能需要管理员权限。
    """
)
async def get_metrics(
    request: Request,
    period_hours: int = 24,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """获取系统指标"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    api_logger.info(
        f"📊 查询系统指标",
        extra={
            "request_id": request_id,
            "period_hours": period_hours
        }
    )

    # TODO: 从数据库或监控系统中获取实际指标
    # 这里提供模拟数据作为示例

    period_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    period_end = datetime.now()

    # 模拟指标数据
    metrics = MetricsResponse(
        total_tasks=156,
        completed_tasks=142,
        failed_tasks=14,
        average_processing_time=185.2,  # 秒
        total_cost=12.45,  # 美元
        ai_provider_usage={
            "openai": 89,
            "gemini": 45,
            "claude": 22
        },
        tts_provider_usage={
            "openai": 78,
            "elevenlabs": 52,
            "azure": 26
        },
        period_start=period_start,
        period_end=period_end
    )

    return metrics


@router.get(
    "/ping",
    summary="简单连通性测试",
    description="简单的ping端点，用于负载均衡器或监控系统的连通性检查。"
)
async def ping():
    """简单ping测试"""
    return {
        "status": "pong",
        "timestamp": datetime.now().isoformat(),
        "version": settings.app_version
    }


@router.get(
    "/ready",
    summary="就绪状态检查",
    description="""
    检查服务是否已准备好接收请求。

    与 /health 的区别：
    - /ready: 检查服务是否已完全启动并准备好处理请求
    - /health: 检查服务运行时的健康状态

    返回状态：
    - ready: 服务已就绪
    - not_ready: 服务尚未就绪
    """
)
async def readiness_check(
    request: Request,
    app_settings: settings.__class__ = Depends(get_settings)
):
    """就绪状态检查"""

    request_id = getattr(request.state, 'request_id', 'unknown')

    # 检查关键组件是否就绪
    checks = {
        "config_loaded": True,  # 配置已加载
        "providers_registered": len(AIProviderFactory.get_registered_providers()) > 0,
        "database_ready": True,  # TODO: 实际检查数据库连接
        "cache_ready": True,  # TODO: 实际检查Redis连接
    }

    all_ready = all(checks.values())
    status = "ready" if all_ready else "not_ready"

    api_logger.info(
        f"🚦 就绪状态检查",
        extra={
            "request_id": request_id,
            "status": status,
            "checks": checks
        }
    )

    return {
        "status": status,
        "timestamp": datetime.now().isoformat(),
        "checks": checks
    }