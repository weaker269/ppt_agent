#!/bin/bash

# PPT-Agent 健康检查脚本

echo "🏥 检查 PPT-Agent 服务健康状态..."

# 检查容器状态
echo "📊 容器状态："
docker-compose ps

echo ""

# 检查主应用健康状态
echo "🔍 主应用健康检查："
if curl -f http://localhost:8000/health >/dev/null 2>&1; then
    echo "✅ 主应用运行正常"

    # 获取详细健康信息
    echo "📋 详细健康信息："
    curl -s http://localhost:8000/api/v1/health | python3 -m json.tool || echo "  - API 响应格式异常"
else
    echo "❌ 主应用不可访问"
fi

echo ""

# 检查 Redis 连接
echo "🔗 Redis 连接检查："
if docker-compose exec -T redis redis-cli ping | grep -q "PONG"; then
    echo "✅ Redis 连接正常"
else
    echo "❌ Redis 连接失败"
fi

echo ""

# 检查 Celery Worker
echo "👷 Celery Worker 检查："
if docker-compose ps celery-worker | grep -q "Up"; then
    echo "✅ Celery Worker 运行中"
else
    echo "❌ Celery Worker 未运行"
fi

echo ""

# 检查 Flower 监控
echo "🌸 Flower 监控检查："
if curl -f http://localhost:5555 >/dev/null 2>&1; then
    echo "✅ Flower 监控可访问"
    echo "🌐 Flower 地址: http://localhost:5555"
else
    echo "❌ Flower 监控不可访问"
fi

echo ""

# 检查日志是否有错误
echo "📝 检查最近的错误日志："
ERROR_COUNT=$(docker-compose logs --tail=100 2>/dev/null | grep -i "error\|exception\|failed" | wc -l)
if [ "$ERROR_COUNT" -gt 0 ]; then
    echo "⚠️  发现 $ERROR_COUNT 条错误日志"
    echo "💡 使用 './scripts/logs.sh' 查看详细日志"
else
    echo "✅ 最近无错误日志"
fi

echo ""
echo "🎯 检查完成！如有问题请查看详细日志。"