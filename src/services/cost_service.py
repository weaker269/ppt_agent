"""
成本追踪服务

提供成本计算、预算管理和成本优化建议相关的功能。
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from collections import defaultdict
from dataclasses import dataclass, asdict

from src.config.logging import worker_logger
from src.config.settings import settings


@dataclass
class CostRecord:
    """成本记录"""
    id: str
    provider: str
    service_type: str  # 'ai' 或 'tts'
    operation: str
    cost_usd: float
    usage_amount: float  # tokens数量或字符数量
    unit: str  # 'tokens' 或 'characters'
    timestamp: str
    task_id: Optional[str] = None
    user_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class BudgetLimit:
    """预算限制"""
    id: str
    name: str
    limit_usd: float
    period: str  # 'daily', 'weekly', 'monthly'
    providers: List[str]  # 适用的提供商
    alert_threshold: float  # 告警阈值（百分比）
    created_at: str
    active: bool = True


class CostService:
    """成本追踪服务类"""

    def __init__(self):
        self.cost_records: List[CostRecord] = []
        self.budget_limits: List[BudgetLimit] = []
        self.cost_cache = {
            'daily': defaultdict(float),
            'weekly': defaultdict(float),
            'monthly': defaultdict(float)
        }

        # 提供商成本配置（每1K units的价格，美元）
        self.provider_pricing = {
            'openai': {
                'gpt-4-turbo': {'input': 0.01, 'output': 0.03},
                'gpt-4': {'input': 0.03, 'output': 0.06},
                'gpt-3.5-turbo': {'input': 0.0015, 'output': 0.002},
                'gpt-4o': {'input': 0.005, 'output': 0.015},
                'gpt-4o-mini': {'input': 0.00015, 'output': 0.0006},
                'tts-1': 0.015,
                'tts-1-hd': 0.030
            },
            'gemini': {
                'gemini-pro': {'input': 0.5, 'output': 1.5},  # 每1M tokens
                'gemini-1.5-pro': {'input': 3.5, 'output': 10.5},
                'gemini-1.5-flash': {'input': 0.075, 'output': 0.3}
            },
            'elevenlabs': {
                'eleven_monolingual_v1': 0.30,
                'eleven_multilingual_v1': 0.30,
                'eleven_multilingual_v2': 0.30,
                'eleven_turbo_v2': 0.20
            }
        }

    async def record_cost(
        self,
        provider: str,
        service_type: str,
        operation: str,
        cost_usd: float,
        usage_amount: float,
        unit: str,
        task_id: Optional[str] = None,
        user_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        记录成本

        Args:
            provider: 提供商名称
            service_type: 服务类型（'ai' 或 'tts'）
            operation: 操作类型
            cost_usd: 成本（美元）
            usage_amount: 使用量
            unit: 单位
            task_id: 任务ID
            user_id: 用户ID
            metadata: 元数据

        Returns:
            str: 成本记录ID
        """
        record_id = f"cost_{int(datetime.now().timestamp() * 1000)}"

        cost_record = CostRecord(
            id=record_id,
            provider=provider,
            service_type=service_type,
            operation=operation,
            cost_usd=cost_usd,
            usage_amount=usage_amount,
            unit=unit,
            timestamp=datetime.now().isoformat(),
            task_id=task_id,
            user_id=user_id,
            metadata=metadata or {}
        )

        self.cost_records.append(cost_record)

        # 更新缓存
        await self._update_cost_cache(cost_record)

        # 检查预算限制
        await self._check_budget_limits(provider, cost_usd)

        worker_logger.info(
            f"成本记录: {provider} - {operation} - ${cost_usd:.4f}",
            extra={
                'record_id': record_id,
                'provider': provider,
                'service_type': service_type,
                'cost': cost_usd,
                'usage': usage_amount,
                'unit': unit
            }
        )

        return record_id

    async def estimate_cost(
        self,
        provider: str,
        service_type: str,
        model: str,
        usage_amount: float,
        unit: str,
        operation_type: str = 'input'
    ) -> float:
        """
        估算成本

        Args:
            provider: 提供商名称
            service_type: 服务类型
            model: 模型名称
            usage_amount: 使用量
            unit: 单位
            operation_type: 操作类型（input/output）

        Returns:
            float: 估算成本（美元）
        """
        try:
            pricing_config = self.provider_pricing.get(provider, {})
            model_pricing = pricing_config.get(model, {})

            if isinstance(model_pricing, dict):
                # AI模型有输入输出不同定价
                unit_price = model_pricing.get(operation_type, 0)
            else:
                # TTS等服务统一定价
                unit_price = model_pricing

            if unit_price == 0:
                worker_logger.warning(f"未找到定价配置: {provider} - {model}")
                return 0.0

            # 根据单位计算成本
            if unit == 'tokens':
                if provider == 'gemini':
                    # Gemini按每百万tokens计费
                    cost = (usage_amount / 1_000_000) * unit_price
                else:
                    # OpenAI按每千tokens计费
                    cost = (usage_amount / 1000) * unit_price
            elif unit == 'characters':
                # TTS按每千字符计费
                cost = (usage_amount / 1000) * unit_price
            else:
                cost = usage_amount * unit_price

            return round(cost, 6)

        except Exception as e:
            worker_logger.error(f"成本估算失败: {e}")
            return 0.0

    async def get_cost_summary(
        self,
        period: str = 'daily',
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取成本摘要

        Args:
            period: 时间周期（'daily', 'weekly', 'monthly'）
            start_date: 开始日期
            end_date: 结束日期

        Returns:
            Dict[str, Any]: 成本摘要
        """
        # 确定时间范围
        if start_date and end_date:
            start_dt = datetime.fromisoformat(start_date)
            end_dt = datetime.fromisoformat(end_date)
        else:
            end_dt = datetime.now()
            if period == 'daily':
                start_dt = end_dt.replace(hour=0, minute=0, second=0, microsecond=0)
            elif period == 'weekly':
                days_since_monday = end_dt.weekday()
                start_dt = end_dt - timedelta(days=days_since_monday)
                start_dt = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)
            elif period == 'monthly':
                start_dt = end_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            else:
                start_dt = end_dt - timedelta(days=1)

        # 过滤记录
        filtered_records = [
            record for record in self.cost_records
            if start_dt <= datetime.fromisoformat(record.timestamp) <= end_dt
        ]

        # 计算统计信息
        total_cost = sum(record.cost_usd for record in filtered_records)

        # 按提供商分组
        provider_costs = defaultdict(float)
        provider_usage = defaultdict(dict)

        for record in filtered_records:
            provider_costs[record.provider] += record.cost_usd

            if record.provider not in provider_usage:
                provider_usage[record.provider] = {
                    'total_usage': 0,
                    'operations': defaultdict(int),
                    'service_types': defaultdict(float)
                }

            provider_usage[record.provider]['total_usage'] += record.usage_amount
            provider_usage[record.provider]['operations'][record.operation] += 1
            provider_usage[record.provider]['service_types'][record.service_type] += record.cost_usd

        # 按服务类型分组
        service_costs = defaultdict(float)
        for record in filtered_records:
            service_costs[record.service_type] += record.cost_usd

        # 计算趋势
        daily_costs = defaultdict(float)
        for record in filtered_records:
            date_key = datetime.fromisoformat(record.timestamp).date().isoformat()
            daily_costs[date_key] += record.cost_usd

        return {
            'period': period,
            'date_range': {
                'start': start_dt.isoformat(),
                'end': end_dt.isoformat()
            },
            'summary': {
                'total_cost_usd': round(total_cost, 4),
                'total_records': len(filtered_records),
                'average_cost_per_record': round(total_cost / len(filtered_records), 4) if filtered_records else 0,
                'cost_by_provider': {k: round(v, 4) for k, v in provider_costs.items()},
                'cost_by_service': {k: round(v, 4) for k, v in service_costs.items()}
            },
            'provider_details': {
                provider: {
                    'total_cost': round(provider_costs[provider], 4),
                    'usage_stats': usage_stats,
                    'cost_percentage': round((provider_costs[provider] / total_cost) * 100, 2) if total_cost > 0 else 0
                }
                for provider, usage_stats in provider_usage.items()
            },
            'daily_trend': dict(daily_costs),
            'generated_at': datetime.now().isoformat()
        }

    async def create_budget_limit(
        self,
        name: str,
        limit_usd: float,
        period: str,
        providers: List[str],
        alert_threshold: float = 0.8
    ) -> str:
        """
        创建预算限制

        Args:
            name: 预算名称
            limit_usd: 限制金额
            period: 周期
            providers: 适用提供商
            alert_threshold: 告警阈值

        Returns:
            str: 预算ID
        """
        budget_id = f"budget_{int(datetime.now().timestamp() * 1000)}"

        budget_limit = BudgetLimit(
            id=budget_id,
            name=name,
            limit_usd=limit_usd,
            period=period,
            providers=providers,
            alert_threshold=alert_threshold,
            created_at=datetime.now().isoformat()
        )

        self.budget_limits.append(budget_limit)

        worker_logger.info(
            f"预算限制已创建: {name} - ${limit_usd} ({period})",
            extra={
                'budget_id': budget_id,
                'limit': limit_usd,
                'period': period,
                'providers': providers
            }
        )

        return budget_id

    async def get_budget_status(self) -> Dict[str, Any]:
        """获取预算状态"""
        budget_status = []

        for budget in self.budget_limits:
            if not budget.active:
                continue

            # 计算当前周期的使用情况
            current_usage = await self._calculate_budget_usage(budget)

            usage_percentage = (current_usage / budget.limit_usd) * 100 if budget.limit_usd > 0 else 0
            remaining_budget = budget.limit_usd - current_usage

            status = 'normal'
            if usage_percentage >= 100:
                status = 'exceeded'
            elif usage_percentage >= budget.alert_threshold * 100:
                status = 'warning'

            budget_status.append({
                'id': budget.id,
                'name': budget.name,
                'limit_usd': budget.limit_usd,
                'current_usage_usd': round(current_usage, 4),
                'remaining_usd': round(remaining_budget, 4),
                'usage_percentage': round(usage_percentage, 2),
                'status': status,
                'period': budget.period,
                'providers': budget.providers,
                'alert_threshold': budget.alert_threshold
            })

        return {
            'budgets': budget_status,
            'overall_status': 'warning' if any(b['status'] in ['warning', 'exceeded'] for b in budget_status) else 'normal',
            'checked_at': datetime.now().isoformat()
        }

    async def get_cost_optimization_suggestions(self) -> List[Dict[str, Any]]:
        """获取成本优化建议"""
        suggestions = []

        # 分析最近30天的数据
        thirty_days_ago = datetime.now() - timedelta(days=30)
        recent_records = [
            record for record in self.cost_records
            if datetime.fromisoformat(record.timestamp) >= thirty_days_ago
        ]

        if not recent_records:
            return suggestions

        # 分析高成本提供商
        provider_costs = defaultdict(float)
        for record in recent_records:
            provider_costs[record.provider] += record.cost_usd

        total_cost = sum(provider_costs.values())

        for provider, cost in provider_costs.items():
            cost_percentage = (cost / total_cost) * 100 if total_cost > 0 else 0

            if cost_percentage > 50:
                suggestions.append({
                    'type': 'high_cost_provider',
                    'priority': 'high',
                    'title': f'{provider} 成本占比过高',
                    'description': f'{provider} 占总成本的 {cost_percentage:.1f}%，建议优化使用策略',
                    'savings_potential': 'high',
                    'actions': [
                        '考虑使用更便宜的模型',
                        '优化请求频率',
                        '实施缓存策略'
                    ]
                })

        # 分析使用模式
        operation_costs = defaultdict(float)
        operation_counts = defaultdict(int)

        for record in recent_records:
            operation_costs[record.operation] += record.cost_usd
            operation_counts[record.operation] += 1

        for operation, cost in operation_costs.items():
            avg_cost = cost / operation_counts[operation]

            if avg_cost > 0.1:  # 平均每次操作超过0.1美元
                suggestions.append({
                    'type': 'expensive_operation',
                    'priority': 'medium',
                    'title': f'{operation} 操作成本较高',
                    'description': f'平均每次 {operation} 操作成本 ${avg_cost:.4f}',
                    'savings_potential': 'medium',
                    'actions': [
                        '检查输入数据大小',
                        '优化处理逻辑',
                        '考虑批处理'
                    ]
                })

        # 检查预算超支
        budget_status = await self.get_budget_status()
        for budget in budget_status['budgets']:
            if budget['status'] == 'exceeded':
                suggestions.append({
                    'type': 'budget_exceeded',
                    'priority': 'critical',
                    'title': f'预算 "{budget["name"]}" 已超支',
                    'description': f'当前使用 ${budget["current_usage_usd"]:.4f}，超出预算 ${budget["current_usage_usd"] - budget["limit_usd"]:.4f}',
                    'savings_potential': 'critical',
                    'actions': [
                        '立即暂停非必要操作',
                        '调整使用策略',
                        '增加预算限制'
                    ]
                })

        return suggestions

    async def _update_cost_cache(self, record: CostRecord):
        """更新成本缓存"""
        record_date = datetime.fromisoformat(record.timestamp)

        # 日缓存
        daily_key = record_date.date().isoformat()
        self.cost_cache['daily'][daily_key] += record.cost_usd

        # 周缓存
        week_start = record_date - timedelta(days=record_date.weekday())
        weekly_key = week_start.date().isoformat()
        self.cost_cache['weekly'][weekly_key] += record.cost_usd

        # 月缓存
        monthly_key = record_date.replace(day=1).date().isoformat()
        self.cost_cache['monthly'][monthly_key] += record.cost_usd

    async def _check_budget_limits(self, provider: str, cost: float):
        """检查预算限制"""
        for budget in self.budget_limits:
            if not budget.active or provider not in budget.providers:
                continue

            current_usage = await self._calculate_budget_usage(budget)
            usage_percentage = (current_usage / budget.limit_usd) * 100 if budget.limit_usd > 0 else 0

            # 检查告警阈值
            if usage_percentage >= budget.alert_threshold * 100:
                worker_logger.warning(
                    f"预算告警: {budget.name} 使用率 {usage_percentage:.1f}%",
                    extra={
                        'budget_id': budget.id,
                        'usage_percentage': usage_percentage,
                        'current_usage': current_usage,
                        'limit': budget.limit_usd
                    }
                )

            # 检查是否超出预算
            if usage_percentage >= 100:
                worker_logger.error(
                    f"预算超支: {budget.name} 使用率 {usage_percentage:.1f}%",
                    extra={
                        'budget_id': budget.id,
                        'usage_percentage': usage_percentage,
                        'current_usage': current_usage,
                        'limit': budget.limit_usd
                    }
                )

    async def _calculate_budget_usage(self, budget: BudgetLimit) -> float:
        """计算预算使用情况"""
        # 计算当前周期的开始时间
        now = datetime.now()

        if budget.period == 'daily':
            start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif budget.period == 'weekly':
            days_since_monday = now.weekday()
            start_time = now - timedelta(days=days_since_monday)
            start_time = start_time.replace(hour=0, minute=0, second=0, microsecond=0)
        elif budget.period == 'monthly':
            start_time = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            start_time = now - timedelta(days=1)

        # 计算适用记录的总成本
        applicable_records = [
            record for record in self.cost_records
            if (record.provider in budget.providers and
                datetime.fromisoformat(record.timestamp) >= start_time)
        ]

        return sum(record.cost_usd for record in applicable_records)

    async def export_cost_data(
        self,
        format_type: str = 'json',
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        导出成本数据

        Args:
            format_type: 导出格式
            start_date: 开始日期
            end_date: 结束日期

        Returns:
            Dict[str, Any]: 导出结果
        """
        # 过滤数据
        if start_date and end_date:
            start_dt = datetime.fromisoformat(start_date)
            end_dt = datetime.fromisoformat(end_date)

            filtered_records = [
                record for record in self.cost_records
                if start_dt <= datetime.fromisoformat(record.timestamp) <= end_dt
            ]
        else:
            filtered_records = self.cost_records

        # 转换为字典格式
        export_data = {
            'export_info': {
                'format': format_type,
                'record_count': len(filtered_records),
                'date_range': {
                    'start': start_date or 'beginning',
                    'end': end_date or 'now'
                },
                'exported_at': datetime.now().isoformat()
            },
            'cost_records': [asdict(record) for record in filtered_records],
            'summary': await self.get_cost_summary(
                start_date=start_date,
                end_date=end_date
            )
        }

        return export_data


# 全局成本服务实例
cost_service = CostService()