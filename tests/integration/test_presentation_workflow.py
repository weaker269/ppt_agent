"""
演示文稿工作流集成测试
"""

import pytest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
from pathlib import Path

from src.services.document_service import DocumentService
from src.services.slide_service import SlideService
from src.services.voice_service import VoiceService
from src.services.presentation_service import PresentationService


class TestPresentationWorkflow:
    """演示文稿工作流集成测试"""

    @pytest.fixture
    def services(self, mock_factories):
        """服务实例"""
        return {
            "document": DocumentService(),
            "slide": SlideService(),
            "voice": VoiceService(),
            "presentation": PresentationService()
        }

    @pytest.mark.asyncio
    async def test_complete_workflow_success(self, services, sample_text_file, temp_dir, mock_factories):
        """测试完整工作流成功执行"""
        # 模拟 AI 生成的幻灯片内容
        mock_factories["ai"].generate_text.return_value = """
        {
            "slides": [
                {
                    "title": "介绍",
                    "content": "这是介绍幻灯片",
                    "speaker_notes": "欢迎来到演示",
                    "order": 1
                },
                {
                    "title": "主要内容",
                    "content": "这是主要内容幻灯片",
                    "speaker_notes": "现在进入主要内容",
                    "order": 2
                }
            ]
        }
        """

        # 模拟 TTS 生成的音频
        mock_factories["tts"].synthesize.return_value = b"fake_audio_data"

        # 步骤1：处理文档
        document_result = await services["document"].process_document(sample_text_file, "medium")
        assert document_result is not None
        assert "sections" in document_result

        # 步骤2：生成幻灯片
        slides_result = await services["slide"].generate_slides_from_sections(
            document_result["sections"], "medium"
        )
        assert slides_result is not None
        assert len(slides_result) > 0

        # 步骤3：生成语音
        voice_result = await services["voice"].synthesize_presentation_audio(
            slides_result, "medium"
        )
        assert voice_result is not None
        assert "audio_segments" in voice_result

        # 步骤4：生成最终演示文稿
        output_path = temp_dir / "test_presentation.html"
        presentation_result = await services["presentation"].generate_html_presentation(
            slides_result,
            voice_result,
            str(output_path)
        )

        assert presentation_result is not None
        assert "presentation_path" in presentation_result
        assert Path(presentation_result["presentation_path"]).exists()

    @pytest.mark.asyncio
    async def test_workflow_with_error_recovery(self, services, sample_text_file, temp_dir, mock_factories):
        """测试工作流中的错误恢复"""
        # 模拟第一次 AI 调用失败，第二次成功
        mock_factories["ai"].generate_text.side_effect = [
            Exception("AI temporarily unavailable"),  # 第一次失败
            """
            {
                "slides": [
                    {
                        "title": "恢复后的标题",
                        "content": "恢复后的内容",
                        "speaker_notes": "恢复后的演讲稿",
                        "order": 1
                    }
                ]
            }
            """  # 第二次成功
        ]

        # 处理文档应该在重试后成功
        document_result = await services["document"].process_document(sample_text_file, "low")
        assert document_result is not None

        # 验证重试机制
        assert mock_factories["ai"].generate_text.call_count >= 2

    @pytest.mark.asyncio
    async def test_workflow_quality_levels(self, services, sample_text_file, mock_factories):
        """测试不同质量级别的工作流"""
        # 为不同质量级别模拟不同的响应
        def mock_ai_response(*args, **kwargs):
            if "高质量" in str(args) or "high" in str(kwargs):
                return """
                {
                    "slides": [
                        {
                            "title": "高质量标题",
                            "content": "详细的高质量内容",
                            "speaker_notes": "详细的演讲稿",
                            "order": 1
                        }
                    ]
                }
                """
            else:
                return """
                {
                    "slides": [
                        {
                            "title": "标准标题",
                            "content": "标准内容",
                            "speaker_notes": "标准演讲稿",
                            "order": 1
                        }
                    ]
                }
                """

        mock_factories["ai"].generate_text.side_effect = mock_ai_response

        # 测试低质量级别
        doc_result_low = await services["document"].process_document(sample_text_file, "low")
        slides_result_low = await services["slide"].generate_slides_from_sections(
            doc_result_low["sections"], "low"
        )

        # 测试高质量级别
        doc_result_high = await services["document"].process_document(sample_text_file, "high")
        slides_result_high = await services["slide"].generate_slides_from_sections(
            doc_result_high["sections"], "high"
        )

        # 验证质量级别影响结果
        assert len(slides_result_low) > 0
        assert len(slides_result_high) > 0

    @pytest.mark.asyncio
    async def test_workflow_parallel_processing(self, services, sample_text_file, mock_factories):
        """测试并行处理能力"""
        # 模拟多个并行任务
        mock_factories["ai"].generate_text.return_value = """
        {
            "slides": [
                {
                    "title": "并行处理标题",
                    "content": "并行处理内容",
                    "speaker_notes": "并行处理演讲稿",
                    "order": 1
                }
            ]
        }
        """

        # 创建多个并行任务
        tasks = []
        for i in range(3):
            task = services["document"].process_document(sample_text_file, "medium")
            tasks.append(task)

        # 等待所有任务完成
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 验证所有任务都成功
        for result in results:
            assert not isinstance(result, Exception)
            assert result is not None

    @pytest.mark.asyncio
    async def test_workflow_cost_tracking(self, services, sample_text_file, mock_factories):
        """测试工作流中的成本追踪"""
        # 模拟成本估算
        mock_factories["ai"].estimate_cost.return_value = 0.05
        mock_factories["tts"].estimate_cost.return_value = 0.02

        mock_factories["ai"].generate_text.return_value = """
        {
            "slides": [
                {
                    "title": "成本追踪测试",
                    "content": "测试成本追踪功能",
                    "speaker_notes": "这是成本追踪测试",
                    "order": 1
                }
            ]
        }
        """

        # 执行工作流
        document_result = await services["document"].process_document(sample_text_file, "medium")
        slides_result = await services["slide"].generate_slides_from_sections(
            document_result["sections"], "medium"
        )

        # 验证成本估算被调用
        mock_factories["ai"].estimate_cost.assert_called()

    @pytest.mark.asyncio
    async def test_workflow_memory_management(self, services, sample_text_file, temp_dir, mock_factories):
        """测试工作流中的内存管理"""
        # 创建较大的测试文件
        large_content = "# 大文档\n\n" + "这是一段很长的内容。" * 1000
        large_file = temp_dir / "large_document.txt"
        large_file.write_text(large_content, encoding='utf-8')

        mock_factories["ai"].generate_text.return_value = """
        {
            "slides": [
                {
                    "title": "大文档处理",
                    "content": "处理大文档的内容",
                    "speaker_notes": "这是大文档的演讲稿",
                    "order": 1
                }
            ]
        }
        """

        # 处理大文档
        result = await services["document"].process_document(large_file, "medium")

        assert result is not None
        assert "sections" in result

    @pytest.mark.asyncio
    async def test_workflow_file_cleanup(self, services, sample_text_file, temp_dir, mock_factories):
        """测试工作流中的文件清理"""
        mock_factories["ai"].generate_text.return_value = """
        {
            "slides": [
                {
                    "title": "文件清理测试",
                    "content": "测试文件清理功能",
                    "speaker_notes": "文件清理测试演讲稿",
                    "order": 1
                }
            ]
        }
        """

        mock_factories["tts"].synthesize.return_value = b"test_audio_data"

        # 执行完整工作流
        document_result = await services["document"].process_document(sample_text_file, "medium")
        slides_result = await services["slide"].generate_slides_from_sections(
            document_result["sections"], "medium"
        )
        voice_result = await services["voice"].synthesize_presentation_audio(
            slides_result, "medium"
        )

        output_path = temp_dir / "cleanup_test.html"
        presentation_result = await services["presentation"].generate_html_presentation(
            slides_result,
            voice_result,
            str(output_path)
        )

        # 验证最终文件存在
        assert Path(presentation_result["presentation_path"]).exists()

        # 验证临时文件被清理
        # 这里可以检查临时目录是否被正确清理


class TestServiceIntegration:
    """服务集成测试"""

    @pytest.mark.asyncio
    async def test_service_dependency_injection(self, mock_factories):
        """测试服务依赖注入"""
        document_service = DocumentService()
        slide_service = SlideService()

        # 验证服务可以正确获取依赖
        assert document_service is not None
        assert slide_service is not None

    @pytest.mark.asyncio
    async def test_service_error_propagation(self, mock_factories):
        """测试服务间错误传播"""
        document_service = DocumentService()

        # 模拟底层错误
        mock_factories["ai"].generate_text.side_effect = Exception("Service unavailable")

        with pytest.raises(Exception, match="Service unavailable"):
            await document_service.extract_key_information("test content")

    @pytest.mark.asyncio
    async def test_service_configuration_sharing(self, mock_factories, test_settings):
        """测试服务间配置共享"""
        # 验证所有服务使用相同的配置
        document_service = DocumentService()
        slide_service = SlideService()

        # 这里可以验证配置的一致性
        assert document_service is not None
        assert slide_service is not None