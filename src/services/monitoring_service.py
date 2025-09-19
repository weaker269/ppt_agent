"""
监控服务

提供系统监控、性能追踪和健康检查相关的功能。
"""

import asyncio
import psutil
import time
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
from collections import defaultdict, deque
import threading

from src.config.logging import worker_logger
from src.config.settings import settings


class MonitoringService:
    """监控服务类"""

    def __init__(self):
        self.metrics = {
            'requests': defaultdict(int),
            'response_times': defaultdict(list),
            'errors': defaultdict(int),
            'active_tasks': defaultdict(int),
            'system_resources': deque(maxlen=100),
            'provider_usage': defaultdict(int),
            'cost_tracking': defaultdict(float)
        }

        self.start_time = datetime.now()
        self.health_checks = {}
        self.alerts = []
        self._monitoring_active = False
        self._monitoring_thread = None

    async def start_monitoring(self):
        """启动监控服务"""
        if self._monitoring_active:
            return

        self._monitoring_active = True
        self._monitoring_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self._monitoring_thread.start()

        worker_logger.info("监控服务已启动")

    async def stop_monitoring(self):
        """停止监控服务"""
        self._monitoring_active = False
        if self._monitoring_thread:
            self._monitoring_thread.join(timeout=5)

        worker_logger.info("监控服务已停止")

    def _monitoring_loop(self):
        """监控循环"""
        while self._monitoring_active:
            try:
                # 收集系统资源信息
                self._collect_system_metrics()

                # 检查阈值和告警
                self._check_alerts()

                # 等待下一次收集
                time.sleep(30)  # 每30秒收集一次

            except Exception as e:
                worker_logger.error(f"监控循环异常: {e}")
                time.sleep(60)  # 出错时等待更长时间

    def _collect_system_metrics(self):
        """收集系统指标"""
        try:
            # CPU使用率
            cpu_percent = psutil.cpu_percent(interval=1)

            # 内存使用率
            memory = psutil.virtual_memory()
            memory_percent = memory.percent

            # 磁盘使用率
            disk = psutil.disk_usage('/')
            disk_percent = disk.percent

            # 网络IO
            network = psutil.net_io_counters()

            # 进程信息
            process = psutil.Process()
            process_memory = process.memory_info().rss / 1024 / 1024  # MB

            system_metrics = {
                'timestamp': datetime.now().isoformat(),
                'cpu_percent': cpu_percent,
                'memory_percent': memory_percent,
                'memory_available_gb': memory.available / 1024 / 1024 / 1024,
                'disk_percent': disk_percent,
                'disk_free_gb': disk.free / 1024 / 1024 / 1024,
                'network_bytes_sent': network.bytes_sent,
                'network_bytes_recv': network.bytes_recv,
                'process_memory_mb': process_memory,
                'process_cpu_percent': process.cpu_percent()
            }

            self.metrics['system_resources'].append(system_metrics)

        except Exception as e:
            worker_logger.warning(f"系统指标收集失败: {e}")

    def _check_alerts(self):
        """检查告警条件"""
        if not self.metrics['system_resources']:
            return

        latest_metrics = self.metrics['system_resources'][-1]

        # CPU使用率告警
        if latest_metrics['cpu_percent'] > 80:
            self._create_alert(
                'high_cpu',
                f"CPU使用率过高: {latest_metrics['cpu_percent']:.1f}%",
                'warning'
            )

        # 内存使用率告警
        if latest_metrics['memory_percent'] > 85:
            self._create_alert(
                'high_memory',
                f"内存使用率过高: {latest_metrics['memory_percent']:.1f}%",
                'warning'
            )

        # 磁盘空间告警
        if latest_metrics['disk_percent'] > 90:
            self._create_alert(
                'low_disk_space',
                f"磁盘空间不足: {latest_metrics['disk_percent']:.1f}%",
                'critical'
            )

        # 错误率告警
        self._check_error_rate_alerts()

    def _check_error_rate_alerts(self):
        """检查错误率告警"""
        total_requests = sum(self.metrics['requests'].values())
        total_errors = sum(self.metrics['errors'].values())

        if total_requests > 0:
            error_rate = total_errors / total_requests
            if error_rate > 0.1:  # 错误率超过10%
                self._create_alert(
                    'high_error_rate',
                    f"错误率过高: {error_rate:.2%}",
                    'critical'
                )

    def _create_alert(self, alert_type: str, message: str, severity: str):
        """创建告警"""
        # 检查是否在短时间内已经有相同类型的告警
        recent_alerts = [
            alert for alert in self.alerts
            if alert['type'] == alert_type and
            datetime.fromisoformat(alert['timestamp']) > datetime.now() - timedelta(minutes=15)
        ]

        if recent_alerts:
            return  # 避免重复告警

        alert = {
            'id': f"{alert_type}_{int(time.time())}",
            'type': alert_type,
            'message': message,
            'severity': severity,
            'timestamp': datetime.now().isoformat(),
            'resolved': False
        }

        self.alerts.append(alert)
        worker_logger.warning(f"告警: {message}", extra={'alert_type': alert_type, 'severity': severity})

        # 保持告警列表大小
        if len(self.alerts) > 100:
            self.alerts = self.alerts[-100:]

    async def record_request(self, endpoint: str, method: str, response_time: float, status_code: int):
        """记录请求信息"""
        request_key = f"{method}:{endpoint}"

        # 记录请求计数
        self.metrics['requests'][request_key] += 1

        # 记录响应时间
        if len(self.metrics['response_times'][request_key]) >= 100:
            self.metrics['response_times'][request_key].pop(0)
        self.metrics['response_times'][request_key].append(response_time)

        # 记录错误
        if status_code >= 400:
            self.metrics['errors'][request_key] += 1

        # 记录慢请求告警
        if response_time > 10.0:  # 超过10秒
            self._create_alert(
                'slow_request',
                f"慢请求: {request_key} 耗时 {response_time:.2f}s",
                'warning'
            )

    async def record_task_start(self, task_name: str, task_id: str):
        """记录任务开始"""
        self.metrics['active_tasks'][task_name] += 1
        worker_logger.info(f"任务开始: {task_name} ({task_id})")

    async def record_task_completion(self, task_name: str, task_id: str, success: bool, duration: float):
        """记录任务完成"""
        self.metrics['active_tasks'][task_name] = max(0, self.metrics['active_tasks'][task_name] - 1)

        status = "成功" if success else "失败"
        worker_logger.info(
            f"任务完成: {task_name} ({task_id}) - {status}, 耗时: {duration:.2f}s",
            extra={'task_name': task_name, 'task_id': task_id, 'success': success, 'duration': duration}
        )

        # 记录任务失败告警
        if not success:
            self._create_alert(
                'task_failure',
                f"任务失败: {task_name} ({task_id})",
                'warning'
            )

    async def record_provider_usage(self, provider_name: str, operation: str, cost: float = 0.0):
        """记录提供商使用情况"""
        usage_key = f"{provider_name}:{operation}"
        self.metrics['provider_usage'][usage_key] += 1

        if cost > 0:
            self.metrics['cost_tracking'][provider_name] += cost

        worker_logger.debug(
            f"提供商使用: {provider_name} - {operation}",
            extra={'provider': provider_name, 'operation': operation, 'cost': cost}
        )

    async def get_system_status(self) -> Dict[str, Any]:
        """获取系统状态"""
        uptime = datetime.now() - self.start_time

        # 最新系统指标
        latest_metrics = self.metrics['system_resources'][-1] if self.metrics['system_resources'] else {}

        # 请求统计
        total_requests = sum(self.metrics['requests'].values())
        total_errors = sum(self.metrics['errors'].values())
        error_rate = total_errors / total_requests if total_requests > 0 else 0

        # 平均响应时间
        all_response_times = []
        for times in self.metrics['response_times'].values():
            all_response_times.extend(times)

        avg_response_time = sum(all_response_times) / len(all_response_times) if all_response_times else 0

        # 活跃任务数
        total_active_tasks = sum(self.metrics['active_tasks'].values())

        # 总成本
        total_cost = sum(self.metrics['cost_tracking'].values())

        # 未解决的告警
        active_alerts = [alert for alert in self.alerts if not alert['resolved']]

        return {
            'system_info': {
                'uptime_seconds': uptime.total_seconds(),
                'uptime_formatted': str(uptime),
                'status': 'healthy' if len(active_alerts) == 0 else 'warning'
            },
            'current_metrics': latest_metrics,
            'performance': {
                'total_requests': total_requests,
                'total_errors': total_errors,
                'error_rate': error_rate,
                'average_response_time': avg_response_time,
                'active_tasks': total_active_tasks
            },
            'costs': {
                'total_cost_usd': round(total_cost, 4),
                'provider_costs': {k: round(v, 4) for k, v in self.metrics['cost_tracking'].items()}
            },
            'alerts': {
                'active_count': len(active_alerts),
                'recent_alerts': active_alerts[-10:] if active_alerts else []
            }
        }

    async def get_detailed_metrics(self, time_range: str = '1h') -> Dict[str, Any]:
        """获取详细指标"""
        # 解析时间范围
        if time_range == '1h':
            start_time = datetime.now() - timedelta(hours=1)
        elif time_range == '24h':
            start_time = datetime.now() - timedelta(hours=24)
        elif time_range == '7d':
            start_time = datetime.now() - timedelta(days=7)
        else:
            start_time = datetime.now() - timedelta(hours=1)

        # 过滤指定时间范围内的数据
        filtered_metrics = [
            metric for metric in self.metrics['system_resources']
            if datetime.fromisoformat(metric['timestamp']) >= start_time
        ]

        # 计算统计信息
        if filtered_metrics:
            cpu_values = [m['cpu_percent'] for m in filtered_metrics]
            memory_values = [m['memory_percent'] for m in filtered_metrics]

            cpu_stats = {
                'min': min(cpu_values),
                'max': max(cpu_values),
                'avg': sum(cpu_values) / len(cpu_values)
            }

            memory_stats = {
                'min': min(memory_values),
                'max': max(memory_values),
                'avg': sum(memory_values) / len(memory_values)
            }
        else:
            cpu_stats = memory_stats = {'min': 0, 'max': 0, 'avg': 0}

        # 请求统计
        request_stats = {}
        for endpoint, count in self.metrics['requests'].items():
            response_times = self.metrics['response_times'].get(endpoint, [])
            errors = self.metrics['errors'].get(endpoint, 0)

            request_stats[endpoint] = {
                'total_requests': count,
                'total_errors': errors,
                'error_rate': errors / count if count > 0 else 0,
                'avg_response_time': sum(response_times) / len(response_times) if response_times else 0,
                'min_response_time': min(response_times) if response_times else 0,
                'max_response_time': max(response_times) if response_times else 0
            }

        return {
            'time_range': time_range,
            'data_points': len(filtered_metrics),
            'system_metrics': {
                'cpu_stats': cpu_stats,
                'memory_stats': memory_stats,
                'historical_data': filtered_metrics[-50:]  # 最近50个数据点
            },
            'request_metrics': request_stats,
            'provider_usage': dict(self.metrics['provider_usage']),
            'task_metrics': dict(self.metrics['active_tasks'])
        }

    async def get_health_report(self) -> Dict[str, Any]:
        """获取健康报告"""
        health_status = "healthy"
        issues = []

        # 检查系统资源
        if self.metrics['system_resources']:
            latest = self.metrics['system_resources'][-1]

            if latest['cpu_percent'] > 80:
                health_status = "warning"
                issues.append(f"CPU使用率高: {latest['cpu_percent']:.1f}%")

            if latest['memory_percent'] > 85:
                health_status = "warning"
                issues.append(f"内存使用率高: {latest['memory_percent']:.1f}%")

            if latest['disk_percent'] > 90:
                health_status = "critical"
                issues.append(f"磁盘空间不足: {latest['disk_percent']:.1f}%")

        # 检查错误率
        total_requests = sum(self.metrics['requests'].values())
        total_errors = sum(self.metrics['errors'].values())

        if total_requests > 0:
            error_rate = total_errors / total_requests
            if error_rate > 0.1:
                health_status = "critical"
                issues.append(f"错误率过高: {error_rate:.2%}")
            elif error_rate > 0.05:
                health_status = "warning"
                issues.append(f"错误率偏高: {error_rate:.2%}")

        # 检查活跃告警
        active_alerts = [alert for alert in self.alerts if not alert['resolved']]
        critical_alerts = [alert for alert in active_alerts if alert['severity'] == 'critical']

        if critical_alerts:
            health_status = "critical"
        elif active_alerts and health_status == "healthy":
            health_status = "warning"

        return {
            'overall_status': health_status,
            'issues': issues,
            'active_alerts': len(active_alerts),
            'critical_alerts': len(critical_alerts),
            'uptime': (datetime.now() - self.start_time).total_seconds(),
            'last_check': datetime.now().isoformat(),
            'recommendations': self._generate_recommendations(health_status, issues)
        }

    def _generate_recommendations(self, health_status: str, issues: List[str]) -> List[str]:
        """生成改进建议"""
        recommendations = []

        if "CPU使用率高" in str(issues):
            recommendations.append("考虑增加CPU资源或优化CPU密集型任务")

        if "内存使用率高" in str(issues):
            recommendations.append("检查内存泄漏或增加内存资源")

        if "磁盘空间不足" in str(issues):
            recommendations.append("清理临时文件或扩展磁盘空间")

        if "错误率" in str(issues):
            recommendations.append("检查应用程序日志以识别错误根因")

        if health_status == "healthy":
            recommendations.append("系统运行正常，建议保持当前配置")

        return recommendations

    async def resolve_alert(self, alert_id: str) -> bool:
        """解决告警"""
        for alert in self.alerts:
            if alert['id'] == alert_id:
                alert['resolved'] = True
                alert['resolved_at'] = datetime.now().isoformat()
                worker_logger.info(f"告警已解决: {alert_id}")
                return True
        return False

    async def clear_old_data(self, retention_days: int = 7):
        """清理过期数据"""
        cutoff_time = datetime.now() - timedelta(days=retention_days)

        # 清理过期告警
        self.alerts = [
            alert for alert in self.alerts
            if datetime.fromisoformat(alert['timestamp']) > cutoff_time
        ]

        # 重置累积指标（可选）
        if retention_days <= 1:
            self.metrics['requests'].clear()
            self.metrics['errors'].clear()
            self.metrics['provider_usage'].clear()

        worker_logger.info(f"已清理 {retention_days} 天前的监控数据")


# 全局监控服务实例
monitoring_service = MonitoringService()