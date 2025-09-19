"""
监控和成本追踪API端点

提供系统监控、成本查询和健康检查的REST API接口。
"""

from typing import Dict, List, Any, Optional
from fastapi import APIRouter, Query, HTTPException, Depends
from pydantic import BaseModel, Field

from src.services.monitoring_service import monitoring_service
from src.services.cost_service import cost_service
from src.config.logging import worker_logger

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


# Pydantic模型
class SystemStatusResponse(BaseModel):
    """系统状态响应"""
    system_info: Dict[str, Any]
    current_metrics: Dict[str, Any]
    performance: Dict[str, Any]
    costs: Dict[str, Any]
    alerts: Dict[str, Any]


class DetailedMetricsResponse(BaseModel):
    """详细指标响应"""
    time_range: str
    data_points: int
    system_metrics: Dict[str, Any]
    request_metrics: Dict[str, Any]
    provider_usage: Dict[str, Any]
    task_metrics: Dict[str, Any]


class HealthReportResponse(BaseModel):
    """健康报告响应"""
    overall_status: str
    issues: List[str]
    active_alerts: int
    critical_alerts: int
    uptime: float
    last_check: str
    recommendations: List[str]


class CostSummaryResponse(BaseModel):
    """成本摘要响应"""
    period: str
    date_range: Dict[str, str]
    summary: Dict[str, Any]
    provider_details: Dict[str, Any]
    daily_trend: Dict[str, float]
    generated_at: str


class BudgetLimitRequest(BaseModel):
    """预算限制请求"""
    name: str = Field(..., description="预算名称")
    limit_usd: float = Field(..., gt=0, description="预算限制（美元）")
    period: str = Field(..., regex="^(daily|weekly|monthly)$", description="周期")
    providers: List[str] = Field(..., description="适用的提供商列表")
    alert_threshold: float = Field(0.8, ge=0.1, le=1.0, description="告警阈值")


class BudgetStatusResponse(BaseModel):
    """预算状态响应"""
    budgets: List[Dict[str, Any]]
    overall_status: str
    checked_at: str


class CostOptimizationResponse(BaseModel):
    """成本优化建议响应"""
    suggestions: List[Dict[str, Any]]
    generated_at: str


class CostRecordRequest(BaseModel):
    """成本记录请求"""
    provider: str = Field(..., description="提供商名称")
    service_type: str = Field(..., regex="^(ai|tts)$", description="服务类型")
    operation: str = Field(..., description="操作类型")
    cost_usd: float = Field(..., ge=0, description="成本（美元）")
    usage_amount: float = Field(..., ge=0, description="使用量")
    unit: str = Field(..., description="单位")
    task_id: Optional[str] = Field(None, description="任务ID")
    user_id: Optional[str] = Field(None, description="用户ID")
    metadata: Optional[Dict[str, Any]] = Field(None, description="元数据")


# 系统监控端点
@router.get("/status", response_model=SystemStatusResponse, summary="获取系统状态")
async def get_system_status():
    """获取系统整体状态，包括性能指标、成本信息和告警"""
    try:
        status = await monitoring_service.get_system_status()
        return SystemStatusResponse(**status)
    except Exception as e:
        worker_logger.error(f"获取系统状态失败: {e}")
        raise HTTPException(status_code=500, detail="获取系统状态失败")


@router.get("/metrics", response_model=DetailedMetricsResponse, summary="获取详细指标")
async def get_detailed_metrics(
    time_range: str = Query("1h", regex="^(1h|24h|7d)$", description="时间范围")
):
    """获取指定时间范围内的详细系统指标"""
    try:
        metrics = await monitoring_service.get_detailed_metrics(time_range)
        return DetailedMetricsResponse(**metrics)
    except Exception as e:
        worker_logger.error(f"获取详细指标失败: {e}")
        raise HTTPException(status_code=500, detail="获取详细指标失败")


@router.get("/health", response_model=HealthReportResponse, summary="健康检查")
async def get_health_report():
    """获取系统健康报告，包括状态评估和改进建议"""
    try:
        health_report = await monitoring_service.get_health_report()
        return HealthReportResponse(**health_report)
    except Exception as e:
        worker_logger.error(f"获取健康报告失败: {e}")
        raise HTTPException(status_code=500, detail="获取健康报告失败")


@router.post("/alerts/{alert_id}/resolve", summary="解决告警")
async def resolve_alert(alert_id: str):
    """标记指定告警为已解决"""
    try:
        success = await monitoring_service.resolve_alert(alert_id)
        if success:
            return {"message": "告警已解决", "alert_id": alert_id}
        else:
            raise HTTPException(status_code=404, detail="告警不存在")
    except HTTPException:
        raise
    except Exception as e:
        worker_logger.error(f"解决告警失败: {e}")
        raise HTTPException(status_code=500, detail="解决告警失败")


# 成本追踪端点
@router.get("/costs/summary", response_model=CostSummaryResponse, summary="获取成本摘要")
async def get_cost_summary(
    period: str = Query("daily", regex="^(daily|weekly|monthly)$", description="统计周期"),
    start_date: Optional[str] = Query(None, description="开始日期（ISO格式）"),
    end_date: Optional[str] = Query(None, description="结束日期（ISO格式）")
):
    """获取指定时间周期的成本摘要统计"""
    try:
        summary = await cost_service.get_cost_summary(period, start_date, end_date)
        return CostSummaryResponse(**summary)
    except Exception as e:
        worker_logger.error(f"获取成本摘要失败: {e}")
        raise HTTPException(status_code=500, detail="获取成本摘要失败")


@router.post("/costs/record", summary="记录成本")
async def record_cost(cost_record: CostRecordRequest):
    """手动记录成本数据"""
    try:
        record_id = await cost_service.record_cost(
            provider=cost_record.provider,
            service_type=cost_record.service_type,
            operation=cost_record.operation,
            cost_usd=cost_record.cost_usd,
            usage_amount=cost_record.usage_amount,
            unit=cost_record.unit,
            task_id=cost_record.task_id,
            user_id=cost_record.user_id,
            metadata=cost_record.metadata
        )
        return {"message": "成本记录成功", "record_id": record_id}
    except Exception as e:
        worker_logger.error(f"记录成本失败: {e}")
        raise HTTPException(status_code=500, detail="记录成本失败")


@router.post("/costs/estimate", summary="估算成本")
async def estimate_cost(
    provider: str = Query(..., description="提供商名称"),
    service_type: str = Query(..., regex="^(ai|tts)$", description="服务类型"),
    model: str = Query(..., description="模型名称"),
    usage_amount: float = Query(..., gt=0, description="使用量"),
    unit: str = Query(..., description="单位"),
    operation_type: str = Query("input", regex="^(input|output)$", description="操作类型")
):
    """估算指定操作的成本"""
    try:
        estimated_cost = await cost_service.estimate_cost(
            provider=provider,
            service_type=service_type,
            model=model,
            usage_amount=usage_amount,
            unit=unit,
            operation_type=operation_type
        )
        return {
            "provider": provider,
            "model": model,
            "usage_amount": usage_amount,
            "unit": unit,
            "estimated_cost_usd": estimated_cost
        }
    except Exception as e:
        worker_logger.error(f"成本估算失败: {e}")
        raise HTTPException(status_code=500, detail="成本估算失败")


# 预算管理端点
@router.post("/budgets", summary="创建预算限制")
async def create_budget_limit(budget: BudgetLimitRequest):
    """创建新的预算限制"""
    try:
        budget_id = await cost_service.create_budget_limit(
            name=budget.name,
            limit_usd=budget.limit_usd,
            period=budget.period,
            providers=budget.providers,
            alert_threshold=budget.alert_threshold
        )
        return {"message": "预算限制已创建", "budget_id": budget_id}
    except Exception as e:
        worker_logger.error(f"创建预算限制失败: {e}")
        raise HTTPException(status_code=500, detail="创建预算限制失败")


@router.get("/budgets/status", response_model=BudgetStatusResponse, summary="获取预算状态")
async def get_budget_status():
    """获取所有预算限制的当前状态"""
    try:
        status = await cost_service.get_budget_status()
        return BudgetStatusResponse(**status)
    except Exception as e:
        worker_logger.error(f"获取预算状态失败: {e}")
        raise HTTPException(status_code=500, detail="获取预算状态失败")


@router.get("/costs/optimization", response_model=CostOptimizationResponse, summary="获取成本优化建议")
async def get_cost_optimization_suggestions():
    """获取基于使用模式的成本优化建议"""
    try:
        suggestions = await cost_service.get_cost_optimization_suggestions()
        return CostOptimizationResponse(
            suggestions=suggestions,
            generated_at=cost_service.cost_records[-1].timestamp if cost_service.cost_records else ""
        )
    except Exception as e:
        worker_logger.error(f"获取成本优化建议失败: {e}")
        raise HTTPException(status_code=500, detail="获取成本优化建议失败")


@router.get("/costs/export", summary="导出成本数据")
async def export_cost_data(
    format_type: str = Query("json", regex="^(json|csv)$", description="导出格式"),
    start_date: Optional[str] = Query(None, description="开始日期"),
    end_date: Optional[str] = Query(None, description="结束日期")
):
    """导出指定时间范围的成本数据"""
    try:
        export_data = await cost_service.export_cost_data(
            format_type=format_type,
            start_date=start_date,
            end_date=end_date
        )
        return export_data
    except Exception as e:
        worker_logger.error(f"导出成本数据失败: {e}")
        raise HTTPException(status_code=500, detail="导出成本数据失败")


# 性能监控端点
@router.post("/metrics/request", summary="记录请求指标")
async def record_request_metrics(
    endpoint: str = Query(..., description="API端点"),
    method: str = Query(..., description="HTTP方法"),
    response_time: float = Query(..., gt=0, description="响应时间（秒）"),
    status_code: int = Query(..., ge=100, le=599, description="HTTP状态码")
):
    """记录API请求的性能指标"""
    try:
        await monitoring_service.record_request(endpoint, method, response_time, status_code)
        return {"message": "请求指标已记录"}
    except Exception as e:
        worker_logger.error(f"记录请求指标失败: {e}")
        raise HTTPException(status_code=500, detail="记录请求指标失败")


@router.post("/metrics/task", summary="记录任务指标")
async def record_task_metrics(
    task_name: str = Query(..., description="任务名称"),
    task_id: str = Query(..., description="任务ID"),
    action: str = Query(..., regex="^(start|complete)$", description="动作类型"),
    success: Optional[bool] = Query(None, description="任务是否成功（完成时必填）"),
    duration: Optional[float] = Query(None, ge=0, description="任务耗时（完成时必填）")
):
    """记录任务执行的性能指标"""
    try:
        if action == "start":
            await monitoring_service.record_task_start(task_name, task_id)
        elif action == "complete":
            if success is None or duration is None:
                raise HTTPException(status_code=400, detail="完成任务时必须提供success和duration参数")
            await monitoring_service.record_task_completion(task_name, task_id, success, duration)

        return {"message": f"任务{action}指标已记录"}
    except HTTPException:
        raise
    except Exception as e:
        worker_logger.error(f"记录任务指标失败: {e}")
        raise HTTPException(status_code=500, detail="记录任务指标失败")


@router.post("/metrics/provider", summary="记录提供商使用指标")
async def record_provider_usage(
    provider_name: str = Query(..., description="提供商名称"),
    operation: str = Query(..., description="操作类型"),
    cost: float = Query(0.0, ge=0, description="成本")
):
    """记录AI/TTS提供商的使用指标"""
    try:
        await monitoring_service.record_provider_usage(provider_name, operation, cost)
        return {"message": "提供商使用指标已记录"}
    except Exception as e:
        worker_logger.error(f"记录提供商使用指标失败: {e}")
        raise HTTPException(status_code=500, detail="记录提供商使用指标失败")


# 系统维护端点
@router.post("/cleanup", summary="清理过期数据")
async def cleanup_old_data(
    retention_days: int = Query(7, ge=1, le=365, description="数据保留天数")
):
    """清理指定天数之前的监控和成本数据"""
    try:
        await monitoring_service.clear_old_data(retention_days)
        return {"message": f"已清理 {retention_days} 天前的数据"}
    except Exception as e:
        worker_logger.error(f"清理过期数据失败: {e}")
        raise HTTPException(status_code=500, detail="清理过期数据失败")


@router.post("/monitoring/start", summary="启动监控服务")
async def start_monitoring():
    """启动系统监控服务"""
    try:
        await monitoring_service.start_monitoring()
        return {"message": "监控服务已启动"}
    except Exception as e:
        worker_logger.error(f"启动监控服务失败: {e}")
        raise HTTPException(status_code=500, detail="启动监控服务失败")


@router.post("/monitoring/stop", summary="停止监控服务")
async def stop_monitoring():
    """停止系统监控服务"""
    try:
        await monitoring_service.stop_monitoring()
        return {"message": "监控服务已停止"}
    except Exception as e:
        worker_logger.error(f"停止监控服务失败: {e}")
        raise HTTPException(status_code=500, detail="停止监控服务失败")