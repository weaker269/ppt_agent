#!/bin/bash

# PPT-Agent 日志查看脚本

# 默认服务名
SERVICE=${1:-"ppt-agent"}

echo "📝 查看 $SERVICE 服务日志..."

# 检查服务是否存在
if docker-compose ps | grep -q "$SERVICE"; then
    # 实时跟踪日志
    docker-compose logs -f "$SERVICE"
else
    echo "❌ 服务 $SERVICE 不存在或未运行"
    echo "🔍 可用的服务："
    docker-compose ps --format "table {{.Service}}\t{{.State}}"
    echo ""
    echo "💡 使用方法: $0 [服务名]"
    echo "   示例: $0 ppt-agent"
    echo "   示例: $0 celery-worker"
    echo "   示例: $0 redis"
fi