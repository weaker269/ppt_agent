"""
性能测试
"""

import pytest
import asyncio
import time
from unittest.mock import patch, AsyncMock
from concurrent.futures import ThreadPoolExecutor

from src.services.document_service import DocumentService
from src.services.slide_service import SlideService


class TestPerformance:
    """性能测试类"""

    @pytest.mark.asyncio
    async def test_concurrent_document_processing(self, sample_text_file, mock_factories):
        """测试并发文档处理性能"""
        document_service = DocumentService()

        # 模拟快速响应
        mock_factories["ai"].generate_text.return_value = """
        {
            "sections": [
                {
                    "title": "测试标题",
                    "content": "测试内容",
                    "type": "text",
                    "order": 0
                }
            ]
        }
        """

        # 创建多个并发任务
        concurrent_tasks = 10
        start_time = time.time()

        tasks = [
            document_service.process_document(sample_text_file, "medium")
            for _ in range(concurrent_tasks)
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)
        end_time = time.time()

        # 验证性能指标
        total_time = end_time - start_time
        avg_time_per_task = total_time / concurrent_tasks

        # 所有任务应该成功
        successful_results = [r for r in results if not isinstance(r, Exception)]
        assert len(successful_results) == concurrent_tasks

        # 并发处理应该比串行快
        assert total_time < concurrent_tasks * 2  # 假设单个任务不超过2秒

        print(f"并发处理 {concurrent_tasks} 个任务耗时: {total_time:.2f}s")
        print(f"平均每个任务耗时: {avg_time_per_task:.2f}s")

    @pytest.mark.asyncio
    async def test_large_document_processing_time(self, temp_dir, mock_factories):
        """测试大文档处理时间"""
        document_service = DocumentService()

        # 创建大文档
        large_content = "# 大文档标题\n\n" + "这是一段内容。\n\n" * 5000
        large_file = temp_dir / "large_document.txt"
        large_file.write_text(large_content, encoding='utf-8')

        mock_factories["ai"].generate_text.return_value = """
        {
            "sections": [
                {
                    "title": "大文档标题",
                    "content": "处理后的大文档内容",
                    "type": "text",
                    "order": 0
                }
            ]
        }
        """

        start_time = time.time()
        result = await document_service.process_document(large_file, "medium")
        end_time = time.time()

        processing_time = end_time - start_time

        assert result is not None
        assert processing_time < 30  # 大文档处理应在30秒内完成

        print(f"大文档处理耗时: {processing_time:.2f}s")

    @pytest.mark.asyncio
    async def test_memory_usage_during_processing(self, sample_text_file, mock_factories):
        """测试处理过程中的内存使用"""
        import psutil
        import os

        document_service = DocumentService()
        process = psutil.Process(os.getpid())

        # 记录初始内存使用
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB

        mock_factories["ai"].generate_text.return_value = """
        {
            "sections": [
                {
                    "title": "内存测试",
                    "content": "测试内存使用",
                    "type": "text",
                    "order": 0
                }
            ]
        }
        """

        # 处理多个文档
        for i in range(50):
            await document_service.process_document(sample_text_file, "low")

        # 记录最终内存使用
        final_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_increase = final_memory - initial_memory

        print(f"初始内存: {initial_memory:.2f}MB")
        print(f"最终内存: {final_memory:.2f}MB")
        print(f"内存增长: {memory_increase:.2f}MB")

        # 内存增长不应过多（防止内存泄漏）
        assert memory_increase < 100  # 内存增长不超过100MB

    @pytest.mark.asyncio
    async def test_api_response_time(self, test_client, mock_factories):
        """测试 API 响应时间"""
        from io import BytesIO

        # 模拟快速 Celery 任务
        with patch('src.api.v1.presentations.create_presentation_task.delay') as mock_task:
            mock_task.return_value.id = "fast-task-123"

            file_content = "# 快速测试\n\n这是快速测试内容。"
            files = {
                "file": ("fast_test.txt", BytesIO(file_content.encode()), "text/plain")
            }
            data = {
                "quality_level": "low",
                "include_audio": "false"
            }

            start_time = time.time()
            response = test_client.post("/api/v1/presentations", files=files, data=data)
            end_time = time.time()

            response_time = end_time - start_time

            assert response.status_code == 202
            assert response_time < 1.0  # API 响应应在1秒内

            print(f"API 响应时间: {response_time:.3f}s")

    @pytest.mark.asyncio
    async def test_throughput_under_load(self, sample_text_file, mock_factories):
        """测试负载下的吞吐量"""
        document_service = DocumentService()

        # 快速模拟响应
        mock_factories["ai"].generate_text.return_value = """
        {
            "sections": [
                {
                    "title": "吞吐量测试",
                    "content": "测试吞吐量",
                    "type": "text",
                    "order": 0
                }
            ]
        }
        """

        # 测试不同并发级别的吞吐量
        concurrency_levels = [1, 5, 10, 20]
        throughput_results = {}

        for concurrency in concurrency_levels:
            start_time = time.time()

            tasks = [
                document_service.process_document(sample_text_file, "low")
                for _ in range(concurrency)
            ]

            results = await asyncio.gather(*tasks, return_exceptions=True)
            end_time = time.time()

            total_time = end_time - start_time
            successful_tasks = len([r for r in results if not isinstance(r, Exception)])
            throughput = successful_tasks / total_time

            throughput_results[concurrency] = throughput

            print(f"并发级别 {concurrency}: 吞吐量 {throughput:.2f} 任务/秒")

        # 验证在合理范围内吞吐量随并发增加
        assert throughput_results[5] >= throughput_results[1]

    @pytest.mark.asyncio
    async def test_resource_cleanup_performance(self, temp_dir, mock_factories):
        """测试资源清理性能"""
        from src.services.presentation_service import PresentationService

        presentation_service = PresentationService()

        mock_factories["ai"].generate_text.return_value = """
        {
            "slides": [
                {
                    "title": "资源清理测试",
                    "content": "测试资源清理",
                    "speaker_notes": "资源清理测试演讲稿",
                    "order": 1
                }
            ]
        }
        """

        mock_factories["tts"].synthesize.return_value = b"test_audio_data"

        # 创建多个临时文件
        temp_files = []
        for i in range(100):
            temp_file = temp_dir / f"temp_file_{i}.txt"
            temp_file.write_text(f"临时文件 {i}", encoding='utf-8')
            temp_files.append(temp_file)

        # 测试清理性能
        start_time = time.time()

        # 模拟清理操作
        for temp_file in temp_files:
            if temp_file.exists():
                temp_file.unlink()

        end_time = time.time()
        cleanup_time = end_time - start_time

        print(f"清理 {len(temp_files)} 个文件耗时: {cleanup_time:.3f}s")

        # 清理操作应该很快
        assert cleanup_time < 1.0

    @pytest.mark.asyncio
    async def test_cache_performance(self, sample_text_file, mock_factories):
        """测试缓存性能"""
        document_service = DocumentService()

        mock_factories["ai"].generate_text.return_value = """
        {
            "sections": [
                {
                    "title": "缓存测试",
                    "content": "测试缓存性能",
                    "type": "text",
                    "order": 0
                }
            ]
        }
        """

        # 第一次处理（缓存未命中）
        start_time = time.time()
        result1 = await document_service.process_document(sample_text_file, "medium")
        first_time = time.time() - start_time

        # 重置模拟调用计数
        mock_factories["ai"].generate_text.reset_mock()

        # 第二次处理（应该使用缓存）
        start_time = time.time()
        result2 = await document_service.process_document(sample_text_file, "medium")
        second_time = time.time() - start_time

        print(f"首次处理耗时: {first_time:.3f}s")
        print(f"缓存处理耗时: {second_time:.3f}s")

        # 结果应该一致
        assert result1 is not None
        assert result2 is not None

        # 如果实现了缓存，第二次应该更快
        # assert second_time < first_time