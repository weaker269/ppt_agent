"""
Celery应用配置

配置Celery异步任务处理系统，支持Redis作为消息代理和结果后端。
"""

from celery import Celery
from celery.signals import after_setup_logger
import logging

from src.config.settings import settings
from src.config.logging import setup_logging, worker_logger


def create_celery_app() -> Celery:
    """创建并配置Celery应用"""

    celery_app = Celery(
        "ppt_agent",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=[
            'src.tasks.document_tasks',
            'src.tasks.generation_tasks',
            'src.tasks.integration_tasks'
        ]
    )

    # Celery配置
    celery_app.conf.update(
        # 任务配置
        task_serializer='json',
        accept_content=['json'],
        result_serializer='json',
        timezone='Asia/Shanghai',
        enable_utc=True,

        # 任务路由配置
        task_routes={
            'src.tasks.document_tasks.*': {'queue': 'document_processing'},
            'src.tasks.generation_tasks.*': {'queue': 'content_generation'},
            'src.tasks.integration_tasks.*': {'queue': 'final_integration'},
        },

        # Worker配置
        worker_prefetch_multiplier=1,  # 防止内存问题
        worker_max_tasks_per_child=1000,  # 防止内存泄漏
        worker_concurrency=settings.worker_concurrency,

        # 任务执行配置
        task_soft_time_limit=settings.total_task_timeout - 60,  # 软限制
        task_time_limit=settings.total_task_timeout,  # 硬限制
        task_acks_late=True,  # 任务完成后再确认
        worker_disable_rate_limits=False,

        # 结果配置
        result_expires=3600 * 24,  # 结果保存24小时
        result_persistent=True,

        # 监控配置
        worker_send_task_events=True,
        task_send_sent_event=True,

        # 错误处理
        task_reject_on_worker_lost=True,
        task_ignore_result=False,

        # 队列配置
        task_default_queue='default',
        task_default_exchange='ppt_agent',
        task_default_exchange_type='direct',
        task_default_routing_key='default',

        # 高级配置
        broker_connection_retry=True,
        broker_connection_retry_on_startup=True,
        broker_connection_max_retries=10,
    )

    # 队列配置
    celery_app.conf.task_queues = {
        'default': {
            'exchange': 'ppt_agent',
            'exchange_type': 'direct',
            'routing_key': 'default',
        },
        'document_processing': {
            'exchange': 'ppt_agent',
            'exchange_type': 'direct',
            'routing_key': 'document_processing',
        },
        'content_generation': {
            'exchange': 'ppt_agent',
            'exchange_type': 'direct',
            'routing_key': 'content_generation',
        },
        'final_integration': {
            'exchange': 'ppt_agent',
            'exchange_type': 'direct',
            'routing_key': 'final_integration',
        },
    }

    return celery_app


# 创建全局Celery实例
celery_app = create_celery_app()


@after_setup_logger.connect
def setup_celery_logger(logger, *args, **kwargs):
    """设置Celery日志"""
    # 使用我们的自定义日志配置
    setup_logging()
    worker_logger.info("🔧 Celery worker 日志系统已初始化")


# Celery任务基类
class BaseTask(celery_app.Task):
    """基础任务类，提供通用功能"""

    def on_success(self, retval, task_id, args, kwargs):
        """任务成功时的回调"""
        worker_logger.info(
            f"✅ 任务成功完成: {self.name}",
            extra={
                "task_id": task_id,
                "task_name": self.name,
                "result": str(retval)[:200] if retval else None
            }
        )

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """任务失败时的回调"""
        worker_logger.error(
            f"❌ 任务执行失败: {self.name}",
            extra={
                "task_id": task_id,
                "task_name": self.name,
                "exception": str(exc),
                "traceback": str(einfo)
            }
        )

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """任务重试时的回调"""
        worker_logger.warning(
            f"🔄 任务重试: {self.name}",
            extra={
                "task_id": task_id,
                "task_name": self.name,
                "exception": str(exc),
                "retry_count": self.request.retries
            }
        )

    def update_progress(self, current: int, total: int, message: str = None):
        """更新任务进度"""
        progress_data = {
            'current': current,
            'total': total,
            'progress': round((current / total) * 100, 2) if total > 0 else 0,
            'message': message
        }

        self.update_state(
            state='PROGRESS',
            meta=progress_data
        )

        worker_logger.info(
            f"📊 任务进度更新: {self.name}",
            extra={
                "task_id": self.request.id,
                "progress": progress_data['progress'],
                "message": message
            }
        )


# 设置默认任务基类
celery_app.Task = BaseTask


# Celery应用健康检查
def check_celery_health() -> dict:
    """检查Celery应用健康状态"""
    try:
        # 检查broker连接
        with celery_app.connection() as conn:
            conn.ensure_connection(max_retries=3)

        # 获取worker统计信息
        inspect = celery_app.control.inspect()
        stats = inspect.stats()
        active_tasks = inspect.active()

        return {
            "status": "healthy",
            "broker_connected": True,
            "workers": len(stats) if stats else 0,
            "active_tasks": sum(len(tasks) for tasks in active_tasks.values()) if active_tasks else 0,
            "stats": stats
        }

    except Exception as e:
        return {
            "status": "unhealthy",
            "broker_connected": False,
            "error": str(e)
        }


# 任务装饰器工厂
def create_task_decorator(**kwargs):
    """创建任务装饰器，提供默认配置"""
    default_config = {
        'bind': True,
        'autoretry_for': (Exception,),
        'retry_kwargs': {'max_retries': 3, 'countdown': 60},
        'retry_backoff': True,
        'retry_jitter': True,
    }
    default_config.update(kwargs)
    return celery_app.task(**default_config)


if __name__ == '__main__':
    # 开发环境下直接启动worker
    celery_app.start()