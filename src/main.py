"""
FastAPI应用主入口

PPT-Agent的主要API服务，提供文档到演示文稿转换功能。
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import time
import uuid
from datetime import datetime

from src.config.settings import settings
from src.config.logging import setup_logging, api_logger
from src.api.v1 import presentations, health, monitoring
from src.schemas import ErrorResponse
from src.factories import AIProviderFactory, TTSProviderFactory


# 应用生命周期管理
@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动和关闭时的处理逻辑"""
    # 启动时初始化
    api_logger.info("🚀 PPT-Agent API 服务启动中...")

    # 设置日志
    setup_logging()

    # 注册提供商（这里会在后续任务中完成具体实现）
    try:
        # 初始化AI提供商
        ai_health = await AIProviderFactory.health_check_all()
        healthy_ai = [name for name, status in ai_health.items() if status]
        api_logger.info(f"✅ AI提供商初始化完成，健康提供商: {healthy_ai}")

        # 初始化TTS提供商
        tts_health = await TTSProviderFactory.health_check_all()
        healthy_tts = [name for name, status in tts_health.items() if status]
        api_logger.info(f"✅ TTS提供商初始化完成，健康提供商: {healthy_tts}")

        if not healthy_ai or not healthy_tts:
            api_logger.warning("⚠️  部分提供商不可用，系统可能功能受限")

    except Exception as e:
        api_logger.error(f"❌ 提供商初始化失败: {e}")

    api_logger.info("✅ PPT-Agent API 服务启动完成")

    yield  # 应用运行期间

    # 关闭时清理
    api_logger.info("🛑 PPT-Agent API 服务关闭中...")
    AIProviderFactory.clear_cache()
    TTSProviderFactory.clear_cache()
    api_logger.info("✅ PPT-Agent API 服务已关闭")


# 创建FastAPI应用
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="""
    PPT-Agent API - 智能文档到演示文稿转换系统

    ## 功能特性

    - 🤖 **AI驱动处理**: 智能文档分析和内容生成
    - 🔄 **质量控制循环**: 自动评估和内容优化
    - 🎵 **音频旁白**: 高质量的文本转语音
    - 📱 **跨平台兼容**: 支持所有现代浏览器
    - 🔧 **高度可扩展**: 支持多种AI模型和TTS服务

    ## 使用流程

    1. **上传文档**: POST `/api/v1/presentations` 上传.txt或.md文件
    2. **查询状态**: GET `/api/v1/presentations/{task_id}/status` 查看处理进度
    3. **下载结果**: GET `/api/v1/presentations/{task_id}/download` 下载生成的演示文稿

    ## 支持的文件格式

    - `.txt` - 纯文本文档
    - `.md` - Markdown文档

    ## API限制

    - 文件大小: 最大 {max_file_size}MB
    - 处理时间: 最长 {max_processing_time}分钟
    - 并发任务: 最多 {max_concurrent}个

    """.format(
        max_file_size=settings.max_file_size_mb,
        max_processing_time=settings.total_task_timeout // 60,
        max_concurrent=settings.max_concurrent_tasks
    ),
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
    lifespan=lifespan
)

# 中间件配置
if settings.debug:
    # 开发环境允许所有来源的CORS请求
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    # 生产环境限制CORS来源
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://your-domain.com"],  # 根据实际情况修改
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

# 受信任主机中间件（生产环境）
if not settings.debug:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["your-domain.com", "*.your-domain.com"]  # 根据实际情况修改
    )


# 请求日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录API请求日志"""
    # 生成请求ID
    request_id = str(uuid.uuid4())
    start_time = time.time()

    # 记录请求开始
    api_logger.info(
        f"📥 请求开始",
        extra={
            "request_id": request_id,
            "method": request.method,
            "url": str(request.url),
            "client_ip": request.client.host if request.client else "unknown",
            "user_agent": request.headers.get("user-agent", "unknown")
        }
    )

    # 将请求ID添加到请求状态中
    request.state.request_id = request_id

    try:
        # 处理请求
        response = await call_next(request)

        # 计算处理时间
        process_time = time.time() - start_time

        # 记录请求完成
        api_logger.info(
            f"📤 请求完成",
            extra={
                "request_id": request_id,
                "status_code": response.status_code,
                "process_time": f"{process_time:.3f}s"
            }
        )

        # 添加响应头
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time"] = f"{process_time:.3f}"

        return response

    except Exception as e:
        # 记录请求错误
        process_time = time.time() - start_time
        api_logger.error(
            f"❌ 请求失败",
            extra={
                "request_id": request_id,
                "error": str(e),
                "process_time": f"{process_time:.3f}s"
            }
        )
        raise


# 全局异常处理器
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """HTTP异常处理"""
    request_id = getattr(request.state, 'request_id', 'unknown')

    error_response = ErrorResponse(
        error=exc.detail,
        error_code=f"HTTP_{exc.status_code}",
        timestamp=datetime.now(),
        request_id=request_id
    )

    api_logger.warning(
        f"HTTP异常: {exc.status_code} - {exc.detail}",
        extra={"request_id": request_id}
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response.dict(),
        headers={"X-Request-ID": request_id}
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """通用异常处理"""
    request_id = getattr(request.state, 'request_id', 'unknown')

    error_response = ErrorResponse(
        error="内部服务器错误",
        error_code="INTERNAL_SERVER_ERROR",
        details={"exception_type": type(exc).__name__} if settings.debug else None,
        timestamp=datetime.now(),
        request_id=request_id
    )

    api_logger.error(
        f"未处理异常: {type(exc).__name__}: {str(exc)}",
        extra={
            "request_id": request_id,
            "exception_type": type(exc).__name__,
            "exception_detail": str(exc)
        }
    )

    return JSONResponse(
        status_code=500,
        content=error_response.dict(),
        headers={"X-Request-ID": request_id}
    )


# 注册路由
app.include_router(
    presentations.router,
    prefix="/api/v1",
    tags=["presentations"]
)

app.include_router(
    health.router,
    prefix="/api/v1",
    tags=["health"]
)


# 根路径
@app.get("/", include_in_schema=False)
async def root():
    """根路径重定向到API文档"""
    return {
        "message": "Welcome to PPT-Agent API",
        "version": settings.app_version,
        "docs_url": "/docs" if settings.debug else None,
        "health_check": "/api/v1/health"
    }


# 健康检查（简单版本）
@app.get("/health", include_in_schema=False)
async def simple_health():
    """简单健康检查"""
    return {"status": "ok", "timestamp": datetime.now()}


if __name__ == "__main__":
    import uvicorn

    # 开发环境启动配置
    uvicorn.run(
        "src.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
        access_log=False,  # 我们使用自定义的请求日志
    )