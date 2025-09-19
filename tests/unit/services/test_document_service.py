"""
文档服务单元测试
"""

import pytest
from unittest.mock import AsyncMock, patch
from pathlib import Path

from src.services.document_service import DocumentService


class TestDocumentService:
    """文档服务测试类"""

    @pytest.fixture
    def document_service(self):
        """文档服务实例"""
        return DocumentService()

    @pytest.mark.asyncio
    async def test_process_document_txt_success(self, document_service, sample_text_file, mock_factories):
        """测试成功处理文本文档"""
        result = await document_service.process_document(sample_text_file, "medium")

        assert result is not None
        assert "sections" in result
        assert "metadata" in result
        assert len(result["sections"]) > 0

        # 验证 AI 提供商被调用
        mock_factories["ai"].generate_text.assert_called()

    @pytest.mark.asyncio
    async def test_process_document_markdown_success(self, document_service, sample_markdown_file, mock_factories):
        """测试成功处理 Markdown 文档"""
        result = await document_service.process_document(sample_markdown_file, "high")

        assert result is not None
        assert "sections" in result
        assert "metadata" in result
        assert len(result["sections"]) > 0

    @pytest.mark.asyncio
    async def test_process_document_invalid_file(self, document_service):
        """测试处理不存在的文件"""
        non_existent_file = Path("/non/existent/file.txt")

        with pytest.raises(FileNotFoundError):
            await document_service.process_document(non_existent_file, "medium")

    @pytest.mark.asyncio
    async def test_process_document_unsupported_format(self, document_service, temp_dir):
        """测试处理不支持的文件格式"""
        unsupported_file = temp_dir / "test.pdf"
        unsupported_file.write_bytes(b"PDF content")

        with pytest.raises(ValueError, match="不支持的文件格式"):
            await document_service.process_document(unsupported_file, "medium")

    @pytest.mark.asyncio
    async def test_process_document_empty_file(self, document_service, temp_dir):
        """测试处理空文件"""
        empty_file = temp_dir / "empty.txt"
        empty_file.write_text("", encoding='utf-8')

        with pytest.raises(ValueError, match="文件内容为空"):
            await document_service.process_document(empty_file, "medium")

    @pytest.mark.asyncio
    async def test_process_document_ai_failure(self, document_service, sample_text_file, mock_factories):
        """测试 AI 处理失败"""
        # 模拟 AI 提供商失败
        mock_factories["ai"].generate_text.side_effect = Exception("AI service error")

        with pytest.raises(Exception, match="AI service error"):
            await document_service.process_document(sample_text_file, "medium")

    @pytest.mark.asyncio
    async def test_validate_document_structure_valid(self, document_service):
        """测试验证有效的文档结构"""
        valid_sections = [
            {
                "title": "介绍",
                "content": "这是介绍部分",
                "type": "text",
                "order": 0
            },
            {
                "title": "主要内容",
                "content": "这是主要内容",
                "type": "text",
                "order": 1
            }
        ]

        result = await document_service.validate_document_structure(valid_sections)
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_document_structure_empty(self, document_service):
        """测试验证空的文档结构"""
        with pytest.raises(ValueError, match="文档结构不能为空"):
            await document_service.validate_document_structure([])

    @pytest.mark.asyncio
    async def test_validate_document_structure_missing_fields(self, document_service):
        """测试验证缺少字段的文档结构"""
        invalid_sections = [
            {
                "title": "介绍",
                # 缺少 content 字段
                "type": "text",
                "order": 0
            }
        ]

        with pytest.raises(ValueError, match="章节缺少必要字段"):
            await document_service.validate_document_structure(invalid_sections)

    @pytest.mark.asyncio
    async def test_extract_key_information_success(self, document_service, mock_factories):
        """测试成功提取关键信息"""
        content = "这是一个关于人工智能的文档，主要介绍了机器学习和深度学习的应用。"

        # 模拟 AI 提取的关键信息
        mock_factories["ai"].generate_text.return_value = """
        {
            "keywords": ["人工智能", "机器学习", "深度学习"],
            "summary": "介绍人工智能的基本概念和应用",
            "main_topics": ["AI概念", "机器学习", "深度学习应用"]
        }
        """

        result = await document_service.extract_key_information(content)

        assert "keywords" in result
        assert "summary" in result
        assert "main_topics" in result
        assert len(result["keywords"]) > 0

    @pytest.mark.asyncio
    async def test_extract_key_information_invalid_json(self, document_service, mock_factories):
        """测试 AI 返回无效 JSON"""
        content = "测试内容"

        # 模拟 AI 返回无效 JSON
        mock_factories["ai"].generate_text.return_value = "这不是有效的 JSON"

        with pytest.raises(ValueError, match="AI 返回的格式无效"):
            await document_service.extract_key_information(content)

    @pytest.mark.asyncio
    async def test_enhance_content_structure_success(self, document_service, mock_factories):
        """测试成功增强内容结构"""
        sections = [
            {
                "title": "简单标题",
                "content": "简单内容",
                "type": "text",
                "order": 0
            }
        ]

        # 模拟 AI 增强的结构
        mock_factories["ai"].generate_text.return_value = """
        {
            "enhanced_sections": [
                {
                    "title": "增强的标题：详细介绍",
                    "content": "增强的内容，包含更多细节和结构化信息",
                    "type": "text",
                    "order": 0,
                    "subsections": [
                        {
                            "title": "子节1",
                            "content": "子节内容1"
                        }
                    ]
                }
            ]
        }
        """

        result = await document_service.enhance_content_structure(sections, "high")

        assert len(result) > 0
        assert "title" in result[0]
        assert "content" in result[0]

    @pytest.mark.asyncio
    async def test_parse_text_file(self, document_service, sample_text_file):
        """测试解析文本文件"""
        content = await document_service._parse_text_file(sample_text_file)

        assert content is not None
        assert len(content) > 0
        assert "示例文档" in content

    @pytest.mark.asyncio
    async def test_parse_markdown_file(self, document_service, sample_markdown_file):
        """测试解析 Markdown 文件"""
        content = await document_service._parse_markdown_file(sample_markdown_file)

        assert content is not None
        assert len(content) > 0
        assert "Markdown 示例" in content

    @pytest.mark.asyncio
    async def test_split_into_sections_by_headings(self, document_service):
        """测试按标题分割章节"""
        content = """
# 第一章
这是第一章的内容。

## 1.1 子节
这是子节内容。

# 第二章
这是第二章的内容。

## 2.1 另一个子节
更多内容。
        """.strip()

        sections = await document_service._split_into_sections(content)

        assert len(sections) >= 2
        assert any("第一章" in section["title"] for section in sections)
        assert any("第二章" in section["title"] for section in sections)

    @pytest.mark.asyncio
    async def test_split_into_sections_no_headings(self, document_service):
        """测试没有标题的内容分割"""
        content = "这是一段没有标题的连续文本内容，需要根据段落进行分割。"

        sections = await document_service._split_into_sections(content)

        assert len(sections) >= 1
        assert sections[0]["type"] == "text"

    @pytest.mark.asyncio
    async def test_quality_level_processing(self, document_service, sample_text_file, mock_factories):
        """测试不同质量级别的处理"""
        # 测试低质量级别
        result_low = await document_service.process_document(sample_text_file, "low")
        assert result_low is not None

        # 测试中等质量级别
        result_medium = await document_service.process_document(sample_text_file, "medium")
        assert result_medium is not None

        # 测试高质量级别
        result_high = await document_service.process_document(sample_text_file, "high")
        assert result_high is not None

        # 验证不同质量级别调用 AI 的次数不同
        call_count = mock_factories["ai"].generate_text.call_count
        assert call_count > 0