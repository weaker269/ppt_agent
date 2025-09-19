"""
测试辅助工具
"""

import json
import tempfile
from pathlib import Path
from typing import Dict, Any, List
from unittest.mock import AsyncMock, MagicMock


class TestDataGenerator:
    """测试数据生成器"""

    @staticmethod
    def create_sample_document(title: str = "测试文档", content_length: int = 100) -> str:
        """创建示例文档内容"""
        content = f"# {title}\n\n"
        content += "## 介绍\n\n"
        content += "这是一个测试文档的介绍部分。" * (content_length // 10)
        content += "\n\n## 主要内容\n\n"
        content += "这里包含了文档的主要内容。" * (content_length // 10)
        content += "\n\n## 总结\n\n"
        content += "这是文档的总结部分。" * (content_length // 20)
        return content

    @staticmethod
    def create_sample_sections() -> List[Dict[str, Any]]:
        """创建示例章节数据"""
        return [
            {
                "title": "介绍",
                "content": "这是介绍部分的内容",
                "type": "text",
                "order": 0
            },
            {
                "title": "主要内容",
                "content": "这是主要内容部分",
                "type": "text",
                "order": 1
            },
            {
                "title": "总结",
                "content": "这是总结部分的内容",
                "type": "text",
                "order": 2
            }
        ]

    @staticmethod
    def create_sample_slides() -> List[Dict[str, Any]]:
        """创建示例幻灯片数据"""
        return [
            {
                "title": "欢迎",
                "content": "欢迎来到演示文稿",
                "speaker_notes": "这是开场白",
                "order": 1,
                "duration": 30
            },
            {
                "title": "主要观点",
                "content": "这里是主要观点的内容",
                "speaker_notes": "详细解释主要观点",
                "order": 2,
                "duration": 60
            },
            {
                "title": "结论",
                "content": "总结和结论",
                "speaker_notes": "最后的总结",
                "order": 3,
                "duration": 30
            }
        ]

    @staticmethod
    def create_sample_voice_result() -> Dict[str, Any]:
        """创建示例语音结果"""
        return {
            "audio_segments": [
                {
                    "slide_id": 1,
                    "audio_data": b"fake_audio_data_1",
                    "duration": 30.5,
                    "file_path": "/tmp/audio_1.mp3"
                },
                {
                    "slide_id": 2,
                    "audio_data": b"fake_audio_data_2",
                    "duration": 60.2,
                    "file_path": "/tmp/audio_2.mp3"
                }
            ],
            "total_duration": 90.7,
            "audio_format": "mp3",
            "sample_rate": 22050
        }


class MockProviderFactory:
    """模拟提供商工厂"""

    @staticmethod
    def create_mock_ai_provider() -> AsyncMock:
        """创建模拟 AI 提供商"""
        provider = AsyncMock()
        provider.generate_text.return_value = "模拟生成的文本"
        provider.health_check.return_value = True
        provider.estimate_cost.return_value = 0.01
        return provider

    @staticmethod
    def create_mock_tts_provider() -> AsyncMock:
        """创建模拟 TTS 提供商"""
        provider = AsyncMock()
        provider.synthesize.return_value = b"模拟音频数据"
        provider.health_check.return_value = True
        provider.estimate_cost.return_value = 0.005
        return provider


class FileTestHelper:
    """文件测试辅助工具"""

    @staticmethod
    def create_temp_file(content: str, suffix: str = ".txt") -> Path:
        """创建临时文件"""
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix=suffix, delete=False, encoding='utf-8')
        temp_file.write(content)
        temp_file.close()
        return Path(temp_file.name)

    @staticmethod
    def create_temp_directory() -> Path:
        """创建临时目录"""
        return Path(tempfile.mkdtemp())

    @staticmethod
    def cleanup_temp_files(paths: List[Path]):
        """清理临时文件"""
        for path in paths:
            if path.exists():
                if path.is_file():
                    path.unlink()
                elif path.is_dir():
                    import shutil
                    shutil.rmtree(path)


class APITestHelper:
    """API 测试辅助工具"""

    @staticmethod
    def create_upload_file(content: str, filename: str = "test.txt", content_type: str = "text/plain"):
        """创建上传文件对象"""
        from fastapi import UploadFile
        from io import BytesIO

        file_data = BytesIO(content.encode('utf-8'))
        return UploadFile(
            filename=filename,
            file=file_data,
            size=len(content),
            headers={"content-type": content_type}
        )

    @staticmethod
    def assert_api_response(response, expected_status: int, required_fields: List[str] = None):
        """断言 API 响应"""
        assert response.status_code == expected_status

        if required_fields:
            data = response.json()
            for field in required_fields:
                assert field in data


class AssertionHelper:
    """断言辅助工具"""

    @staticmethod
    def assert_valid_task_result(result: Dict[str, Any]):
        """断言有效的任务结果"""
        assert result is not None
        assert isinstance(result, dict)
        assert "task_id" in result or "status" in result

    @staticmethod
    def assert_valid_document_result(result: Dict[str, Any]):
        """断言有效的文档处理结果"""
        assert result is not None
        assert "sections" in result
        assert "metadata" in result
        assert isinstance(result["sections"], list)
        assert len(result["sections"]) > 0

    @staticmethod
    def assert_valid_slides_result(result: List[Dict[str, Any]]):
        """断言有效的幻灯片结果"""
        assert result is not None
        assert isinstance(result, list)
        assert len(result) > 0

        for slide in result:
            assert "title" in slide
            assert "content" in slide
            assert "order" in slide

    @staticmethod
    def assert_valid_voice_result(result: Dict[str, Any]):
        """断言有效的语音结果"""
        assert result is not None
        assert "audio_segments" in result
        assert "total_duration" in result
        assert isinstance(result["audio_segments"], list)
        assert result["total_duration"] > 0

    @staticmethod
    def assert_performance_metrics(duration: float, max_duration: float, operation: str):
        """断言性能指标"""
        assert duration > 0, f"{operation} 耗时必须大于0"
        assert duration < max_duration, f"{operation} 耗时 {duration:.2f}s 超过最大允许时间 {max_duration}s"


class MockCeleryTask:
    """模拟 Celery 任务"""

    def __init__(self, task_id: str = "test-task-123", state: str = "PENDING", result: Any = None):
        self.id = task_id
        self.state = state
        self.result = result
        self.info = {}

    def get(self, timeout: float = None):
        """模拟任务获取"""
        if self.state == "SUCCESS":
            return self.result
        elif self.state == "FAILURE":
            raise Exception("Task failed")
        else:
            raise Exception("Task not ready")


class TestMetrics:
    """测试指标收集"""

    def __init__(self):
        self.metrics = {}

    def record_duration(self, operation: str, duration: float):
        """记录操作耗时"""
        if operation not in self.metrics:
            self.metrics[operation] = []
        self.metrics[operation].append(duration)

    def get_average_duration(self, operation: str) -> float:
        """获取平均耗时"""
        if operation in self.metrics:
            return sum(self.metrics[operation]) / len(self.metrics[operation])
        return 0.0

    def get_max_duration(self, operation: str) -> float:
        """获取最大耗时"""
        if operation in self.metrics:
            return max(self.metrics[operation])
        return 0.0

    def report(self):
        """生成报告"""
        report = {}
        for operation, durations in self.metrics.items():
            report[operation] = {
                "count": len(durations),
                "average": self.get_average_duration(operation),
                "max": self.get_max_duration(operation),
                "min": min(durations) if durations else 0.0
            }
        return report