# PPT-Agent

智能文档到演示文稿转换系统，基于 AI 技术实现文档分析、内容生成和语音合成。

## ✨ 功能特性

- 🤖 **AI驱动处理**: 智能文档分析和内容生成
- 🔄 **质量控制循环**: 自动评估和内容优化
- 🎵 **音频旁白**: 高质量的文本转语音
- 📱 **跨平台兼容**: 支持所有现代浏览器
- 🔧 **高度可扩展**: 支持多种AI模型和TTS服务
- 📊 **监控追踪**: 实时系统监控和成本追踪
- 🐳 **容器化部署**: 完整的 Docker 支持

## 🚀 快速启动

### 前置要求

- Docker 20.10+
- Docker Compose 2.0+
- 至少 4GB 可用内存

### 1. 克隆项目

```bash
git clone <repository-url>
cd ppt_agent
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，配置API密钥等信息
```

### 3. 启动服务

#### 生产环境
```bash
./scripts/start.sh
```

#### 开发环境
```bash
./scripts/dev.sh
```

### 4. 访问服务

- **API 文档**: http://localhost:8000/docs
- **Celery 监控**: http://localhost:5555
- **健康检查**: http://localhost:8000/health

## 📋 管理脚本

| 脚本 | 用途 |
|------|------|
| `./scripts/start.sh` | 启动生产环境 |
| `./scripts/dev.sh` | 启动开发环境 |
| `./scripts/stop.sh` | 停止所有服务 |
| `./scripts/logs.sh [服务名]` | 查看服务日志 |
| `./scripts/health.sh` | 健康检查 |
| `./scripts/backup.sh` | 数据备份 |

## 🏗️ 架构设计

```
PPT-Agent/
├── src/                    # 源代码
│   ├── api/               # API 路由
│   ├── config/            # 配置管理
│   ├── providers/         # AI/TTS 提供商
│   ├── services/          # 业务服务层
│   ├── schemas/           # 数据模型
│   └── celery_app.py      # Celery 配置
├── scripts/               # 管理脚本
├── logs/                  # 日志文件
├── uploads/               # 上传文件
├── temp/                  # 临时文件
└── docker-compose.yml     # 容器编排
```

## 🔧 开发指南

### 本地开发

1. 启动开发环境：
```bash
./scripts/dev.sh
```

2. 代码修改会自动重载

3. 查看日志：
```bash
./scripts/logs.sh ppt-agent-dev
```

### 代码质量

开发环境已集成代码质量工具：

- **Black**: 代码格式化
- **isort**: 导入排序
- **flake8**: 代码检查
- **mypy**: 类型检查

### 测试

```bash
# 运行所有测试
docker-compose exec ppt-agent pytest

# 运行特定测试
docker-compose exec ppt-agent pytest tests/test_api.py

# 生成覆盖率报告
docker-compose exec ppt-agent pytest --cov=src
```

## 📊 监控和运维

### 系统监控

- **实时指标**: CPU、内存、磁盘使用率
- **应用指标**: 请求量、响应时间、错误率
- **告警系统**: 自动告警和通知

### 成本追踪

- **实时成本**: AI/TTS API 调用成本
- **预算管理**: 设置预算限制和告警
- **成本优化**: 自动生成优化建议

### 健康检查

```bash
# 全面健康检查
./scripts/health.sh

# 查看详细状态
curl http://localhost:8000/api/v1/monitoring/status
```

## 🔐 安全配置

### 生产环境注意事项

1. **更改默认密钥**:
```bash
# 生成新的 SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

2. **配置HTTPS**:
   - 使用反向代理（Nginx/Traefik）
   - 配置SSL证书

3. **网络安全**:
   - 限制端口访问
   - 配置防火墙规则

4. **API 密钥管理**:
   - 使用环境变量存储
   - 定期轮换密钥

## 🔄 备份和恢复

### 自动备份

```bash
# 创建备份
./scripts/backup.sh

# 备份文件位置
ls -la backups/
```

### 恢复数据

```bash
# 停止服务
./scripts/stop.sh

# 恢复备份
tar -xzf backups/ppt-agent_backup_YYYYMMDD_HHMMSS.tar.gz

# 重启服务
./scripts/start.sh
```

## 📝 API 使用

### 创建演示文稿

```bash
curl -X POST "http://localhost:8000/api/v1/presentations" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@document.txt" \
  -F "quality_level=high" \
  -F "include_audio=true"
```

### 查询处理状态

```bash
curl "http://localhost:8000/api/v1/presentations/{task_id}/status"
```

### 下载结果

```bash
curl "http://localhost:8000/api/v1/presentations/{task_id}/download" \
  -o presentation.html
```

## 🛠️ 故障排除

### 常见问题

1. **服务无法启动**
   - 检查端口占用：`netstat -tulpn | grep :8000`
   - 查看日志：`./scripts/logs.sh ppt-agent`

2. **API 密钥错误**
   - 检查 .env 文件配置
   - 验证密钥格式和权限

3. **内存不足**
   - 减少并发任务数：`MAX_CONCURRENT_TASKS=2`
   - 增加系统内存

4. **Redis 连接失败**
   - 检查 Redis 服务：`./scripts/logs.sh redis`
   - 验证 Redis URL 配置

### 性能优化

1. **调整并发数**：
```bash
# 根据系统资源调整
MAX_CONCURRENT_TASKS=3
WORKER_CONCURRENCY=2
```

2. **优化超时设置**：
```bash
# 缩短超时时间
TOTAL_TASK_TIMEOUT=1200
```

3. **启用缓存**：
   - Redis 缓存已默认启用
   - 调整缓存过期时间

## 📞 支持

如遇问题，请：

1. 查看日志文件
2. 运行健康检查
3. 查看监控指标
4. 提交 Issue

## 📄 许可证

MIT License