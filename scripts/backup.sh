#!/bin/bash

# PPT-Agent 备份脚本

set -e

BACKUP_DIR="backups"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_NAME="ppt-agent_backup_$TIMESTAMP"

echo "💾 开始备份 PPT-Agent..."

# 创建备份目录
mkdir -p "$BACKUP_DIR"

echo "📦 创建备份归档..."

# 备份应用数据和配置
tar -czf "$BACKUP_DIR/$BACKUP_NAME.tar.gz" \
    --exclude='.venv' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.git' \
    --exclude='node_modules' \
    --exclude='logs/*.log' \
    --exclude='temp/*' \
    --exclude="$BACKUP_DIR" \
    .

echo "📊 备份文件信息："
ls -lh "$BACKUP_DIR/$BACKUP_NAME.tar.gz"

# 备份 Docker 数据卷
echo "🐳 备份 Docker 数据卷..."
if docker volume ls | grep -q "ppt-agent_redis_data"; then
    docker run --rm \
        -v ppt-agent_redis_data:/source:ro \
        -v "$(pwd)/$BACKUP_DIR":/backup \
        alpine tar -czf "/backup/${BACKUP_NAME}_redis_data.tar.gz" -C /source .
    echo "✅ Redis 数据备份完成"
else
    echo "ℹ️  未找到 Redis 数据卷，跳过"
fi

echo "✅ 备份完成！"
echo "📁 备份文件位置: $BACKUP_DIR/"
echo "🗃️  备份文件: $BACKUP_NAME.tar.gz"

# 清理旧备份（保留最近10个）
echo "🧹 清理旧备份文件..."
cd "$BACKUP_DIR"
ls -t ppt-agent_backup_*.tar.gz | tail -n +11 | xargs -r rm
cd ..

echo "📈 当前备份文件："
ls -lt "$BACKUP_DIR"/ppt-agent_backup_*.tar.gz | head -10