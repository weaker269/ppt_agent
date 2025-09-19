#!/bin/bash

# PPT-Agent 开发环境启动脚本

set -e

echo "🛠️  启动 PPT-Agent 开发环境..."

# 检查 Docker 是否安装
if ! command -v docker &> /dev/null; then
    echo "❌ Docker 未安装，请先安装 Docker"
    exit 1
fi

# 检查 Docker Compose 是否安装
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose 未安装，请先安装 Docker Compose"
    exit 1
fi

# 检查 .env 文件是否存在
if [ ! -f .env ]; then
    echo "⚠️  .env 文件不存在，复制示例文件..."
    if [ -f .env.example ]; then
        cp .env.example .env
        echo "✅ 已复制 .env.example 到 .env，请根据需要修改配置"
    else
        echo "❌ .env.example 文件不存在，请手动创建 .env 文件"
        exit 1
    fi
fi

# 创建必要的目录
mkdir -p logs uploads temp

# 构建并启动开发环境
echo "📦 构建开发环境 Docker 镜像..."
docker-compose -f docker-compose.dev.yml build

echo "🔄 启动开发环境..."
docker-compose -f docker-compose.dev.yml up -d

echo "⏳ 等待服务启动..."
sleep 10

# 检查服务状态
echo "📊 检查服务状态..."
docker-compose -f docker-compose.dev.yml ps

# 健康检查
echo "🔍 进行健康检查..."
if curl -f http://localhost:8000/health >/dev/null 2>&1; then
    echo "✅ PPT-Agent 开发环境启动成功！"
    echo "🌐 API 文档: http://localhost:8000/docs"
    echo "📝 查看日志: docker-compose -f docker-compose.dev.yml logs -f"
    echo "🛠️  代码修改会自动重载"
else
    echo "❌ 开发环境启动失败，请查看日志："
    docker-compose -f docker-compose.dev.yml logs ppt-agent-dev
    exit 1
fi