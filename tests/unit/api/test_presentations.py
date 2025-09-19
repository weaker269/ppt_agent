"""
演示文稿 API 单元测试
"""

import pytest
from unittest.mock import patch, MagicMock
from fastapi import status
from io import BytesIO


class TestPresentationsAPI:
    """演示文稿 API 测试类"""

    def test_health_check(self, test_client):
        """测试健康检查端点"""
        response = test_client.get("/health")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "status" in data
        assert "timestamp" in data

    def test_root_endpoint(self, test_client):
        """测试根端点"""
        response = test_client.get("/")
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "message" in data
        assert "version" in data

    @patch('src.api.v1.presentations.create_presentation_task.delay')
    def test_create_presentation_success(self, mock_task, test_client):
        """测试成功创建演示文稿"""
        # 模拟 Celery 任务
        mock_task.return_value.id = "test-task-123"

        # 创建测试文件
        file_content = "# 测试文档\n\n这是一个测试文档。"
        files = {
            "file": ("test.txt", BytesIO(file_content.encode()), "text/plain")
        }
        data = {
            "quality_level": "medium",
            "include_audio": "true"
        }

        response = test_client.post("/api/v1/presentations", files=files, data=data)

        assert response.status_code == status.HTTP_202_ACCEPTED
        result = response.json()
        assert "task_id" in result
        assert result["task_id"] == "test-task-123"
        assert "status" in result
        assert "message" in result

    def test_create_presentation_invalid_file_type(self, test_client):
        """测试上传无效文件类型"""
        file_content = "invalid content"
        files = {
            "file": ("test.pdf", BytesIO(file_content.encode()), "application/pdf")
        }

        response = test_client.post("/api/v1/presentations", files=files)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        result = response.json()
        assert "error" in result

    def test_create_presentation_file_too_large(self, test_client):
        """测试文件过大"""
        # 创建大文件内容
        large_content = "x" * (11 * 1024 * 1024)  # 11MB
        files = {
            "file": ("large.txt", BytesIO(large_content.encode()), "text/plain")
        }

        response = test_client.post("/api/v1/presentations", files=files)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        result = response.json()
        assert "error" in result

    def test_create_presentation_no_file(self, test_client):
        """测试未上传文件"""
        response = test_client.post("/api/v1/presentations")

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    def test_get_task_status_pending(self, mock_result, test_client):
        """测试获取待处理任务状态"""
        # 模拟任务状态
        mock_task = MagicMock()
        mock_task.state = "PENDING"
        mock_task.info = {}
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/status")

        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        assert result["task_id"] == "test-task-123"
        assert result["status"] == "pending"

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    def test_get_task_status_processing(self, mock_result, test_client):
        """测试获取处理中任务状态"""
        mock_task = MagicMock()
        mock_task.state = "PROGRESS"
        mock_task.info = {
            "current_step": "生成幻灯片",
            "progress": 50,
            "total_steps": 4
        }
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/status")

        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        assert result["status"] == "processing"
        assert result["progress"] == 50
        assert "current_step" in result

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    def test_get_task_status_completed(self, mock_result, test_client):
        """测试获取已完成任务状态"""
        mock_task = MagicMock()
        mock_task.state = "SUCCESS"
        mock_task.result = {
            "presentation_path": "/tmp/presentation.html",
            "audio_path": "/tmp/audio.mp3",
            "slides_count": 5,
            "processing_time": 120.5
        }
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/status")

        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        assert result["status"] == "completed"
        assert "result" in result
        assert result["result"]["slides_count"] == 5

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    def test_get_task_status_failed(self, mock_result, test_client):
        """测试获取失败任务状态"""
        mock_task = MagicMock()
        mock_task.state = "FAILURE"
        mock_task.info = {
            "error": "AI 提供商连接失败",
            "error_code": "AI_CONNECTION_ERROR"
        }
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/status")

        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        assert result["status"] == "failed"
        assert "error" in result

    def test_get_task_status_invalid_id(self, test_client):
        """测试无效任务ID"""
        response = test_client.get("/api/v1/presentations/invalid-id/status")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    @patch('builtins.open')
    @patch('os.path.exists')
    def test_download_presentation_success(self, mock_exists, mock_open, mock_result, test_client):
        """测试成功下载演示文稿"""
        # 模拟文件存在
        mock_exists.return_value = True

        # 模拟任务完成
        mock_task = MagicMock()
        mock_task.state = "SUCCESS"
        mock_task.result = {
            "presentation_path": "/tmp/presentation.html"
        }
        mock_result.return_value = mock_task

        # 模拟文件内容
        mock_file = MagicMock()
        mock_file.read.return_value = b"<html>presentation content</html>"
        mock_open.return_value.__enter__.return_value = mock_file

        response = test_client.get("/api/v1/presentations/test-task-123/download")

        assert response.status_code == status.HTTP_200_OK
        assert response.headers["content-type"] == "text/html"

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    def test_download_presentation_not_ready(self, mock_result, test_client):
        """测试下载未完成的演示文稿"""
        mock_task = MagicMock()
        mock_task.state = "PENDING"
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/download")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    def test_download_presentation_failed_task(self, mock_result, test_client):
        """测试下载失败任务的演示文稿"""
        mock_task = MagicMock()
        mock_task.state = "FAILURE"
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/download")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @patch('src.api.v1.presentations.create_presentation_task.AsyncResult')
    @patch('os.path.exists')
    def test_download_presentation_file_not_found(self, mock_exists, mock_result, test_client):
        """测试文件不存在的情况"""
        # 模拟文件不存在
        mock_exists.return_value = False

        mock_task = MagicMock()
        mock_task.state = "SUCCESS"
        mock_task.result = {
            "presentation_path": "/tmp/nonexistent.html"
        }
        mock_result.return_value = mock_task

        response = test_client.get("/api/v1/presentations/test-task-123/download")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_invalid_quality_level(self, test_client):
        """测试无效的质量级别"""
        file_content = "# 测试文档"
        files = {
            "file": ("test.txt", BytesIO(file_content.encode()), "text/plain")
        }
        data = {
            "quality_level": "invalid",  # 无效值
            "include_audio": "true"
        }

        response = test_client.post("/api/v1/presentations", files=files, data=data)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_invalid_include_audio_format(self, test_client):
        """测试无效的音频包含参数"""
        file_content = "# 测试文档"
        files = {
            "file": ("test.txt", BytesIO(file_content.encode()), "text/plain")
        }
        data = {
            "quality_level": "medium",
            "include_audio": "invalid"  # 应该是 true/false
        }

        response = test_client.post("/api/v1/presentations", files=files, data=data)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY