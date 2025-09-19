"""
测试配置文件

包含共享的 fixtures 和测试配置
"""

import pytest
import asyncio
import tempfile
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
from httpx import AsyncClient

from src.main import app
from src.config.settings import settings
from src.factories import AIProviderFactory, TTSProviderFactory


@pytest.fixture(scope="session")
def event_loop():
    """创建事件循环"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def test_client():
    """FastAPI 测试客户端"""
    return TestClient(app)


@pytest.fixture
async def async_client():
    """异步 HTTP 客户端"""
    async with AsyncClient(app=app, base_url="http://test") as client:
        yield client


@pytest.fixture
def temp_dir():
    """临时目录"""
    temp_path = tempfile.mkdtemp()
    yield Path(temp_path)
    shutil.rmtree(temp_path)


@pytest.fixture
def sample_text_file(temp_dir):
    """示例文本文件"""
    file_path = temp_dir / "sample.txt"
    content = """
# 示例文档

## 第一章：介绍
这是一个示例文档，用于测试 PPT-Agent 系统。

## 第二章：功能
PPT-Agent 可以将文档转换为演示文稿。

### 2.1 AI 处理
使用人工智能技术进行内容分析。

### 2.2 语音合成
生成高质量的音频旁白。

## 第三章：总结
PPT-Agent 是一个强大的文档转换工具。
    """.strip()

    file_path.write_text(content, encoding='utf-8')
    return file_path


@pytest.fixture
def sample_markdown_file(temp_dir):
    """示例 Markdown 文件"""
    file_path = temp_dir / "sample.md"
    content = """
# Markdown 示例

## 介绍
这是一个 Markdown 格式的示例文档。

## 特性
- 支持多种格式
- AI 驱动处理
- 高质量输出

## 代码示例
```python
def hello_world():
    print("Hello, World!")
```

## 总结
Markdown 格式很好用。
    """.strip()

    file_path.write_text(content, encoding='utf-8')
    return file_path


@pytest.fixture
def mock_ai_provider():
    """模拟 AI 提供商"""
    provider = AsyncMock()
    provider.generate_text.return_value = "生成的文本内容"
    provider.health_check.return_value = True
    provider.estimate_cost.return_value = 0.01
    return provider


@pytest.fixture
def mock_tts_provider():
    """模拟 TTS 提供商"""
    provider = AsyncMock()
    provider.synthesize.return_value = b"fake_audio_data"
    provider.health_check.return_value = True
    provider.estimate_cost.return_value = 0.005
    return provider


@pytest.fixture
def mock_factories(mock_ai_provider, mock_tts_provider):
    """模拟工厂类"""
    # 模拟 AI 提供商工厂
    AIProviderFactory.get_provider = MagicMock(return_value=mock_ai_provider)
    AIProviderFactory.health_check_all = AsyncMock(return_value={"openai": True})

    # 模拟 TTS 提供商工厂
    TTSProviderFactory.get_provider = MagicMock(return_value=mock_tts_provider)
    TTSProviderFactory.health_check_all = AsyncMock(return_value={"openai": True})

    yield {
        "ai": mock_ai_provider,
        "tts": mock_tts_provider
    }


@pytest.fixture
def test_settings():
    """测试设置"""
    original_debug = settings.debug
    original_log_level = settings.log_level

    # 设置测试环境
    settings.debug = True
    settings.log_level = "DEBUG"

    yield settings

    # 恢复原始设置
    settings.debug = original_debug
    settings.log_level = original_log_level


@pytest.fixture
def mock_celery_task():
    """模拟 Celery 任务"""
    task = MagicMock()
    task.id = "test-task-id"
    task.state = "PENDING"
    task.result = None
    task.info = {}
    return task


class MockRedis:
    """模拟 Redis 客户端"""

    def __init__(self):
        self.data = {}

    async def get(self, key):
        return self.data.get(key)

    async def set(self, key, value, ex=None):
        self.data[key] = value
        return True

    async def delete(self, key):
        self.data.pop(key, None)
        return True

    async def exists(self, key):
        return key in self.data

    async def keys(self, pattern="*"):
        if pattern == "*":
            return list(self.data.keys())
        # 简单的通配符匹配
        import fnmatch
        return [k for k in self.data.keys() if fnmatch.fnmatch(k, pattern)]


@pytest.fixture
def mock_redis():
    """模拟 Redis 连接"""
    return MockRedis()


@pytest.fixture
def presentation_task_data():
    """演示文稿任务数据"""
    return {
        "task_id": "test-task-123",
        "filename": "test_document.txt",
        "quality_level": "high",
        "include_audio": True,
        "status": "pending",
        "progress": 0,
        "result": None,
        "error": None,
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-01T00:00:00Z"
    }


@pytest.fixture
def mock_file_upload():
    """模拟文件上传"""
    from fastapi import UploadFile
    from io import BytesIO

    content = "这是一个测试文档内容"
    file_data = BytesIO(content.encode('utf-8'))

    upload_file = UploadFile(
        filename="test.txt",
        file=file_data,
        size=len(content),
        headers={"content-type": "text/plain"}
    )

    return upload_file