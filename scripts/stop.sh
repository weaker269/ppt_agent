#!/bin/bash

# PPT-Agent 停止脚本

set -e

echo "🛑 停止 PPT-Agent 服务..."

# 检查是否有运行的容器
if [ "$(docker-compose ps -q)" ]; then
    echo "🔄 停止所有服务..."
    docker-compose down

    echo "🧹 清理未使用的容器..."
    docker container prune -f

    echo "✅ 所有服务已停止"
else
    echo "ℹ️  没有运行中的服务"
fi

# 显示当前状态
echo "📊 当前状态："
docker-compose ps