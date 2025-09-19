"""
AI 提供商单元测试
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
import httpx

from src.providers.ai.openai_provider import OpenAIProvider
from src.providers.ai.gemini_provider import GeminiProvider


class TestOpenAIProvider:
    """OpenAI 提供商测试类"""

    @pytest.fixture
    def openai_provider(self):
        """OpenAI 提供商实例"""
        return OpenAIProvider()

    @pytest.mark.asyncio
    async def test_generate_text_success(self, openai_provider):
        """测试成功生成文本"""
        with patch('openai.AsyncOpenAI') as mock_openai:
            # 模拟 OpenAI 响应
            mock_response = MagicMock()
            mock_response.choices = [
                MagicMock(message=MagicMock(content="生成的文本内容"))
            ]
            mock_response.usage = MagicMock(
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150
            )

            mock_client = AsyncMock()
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            result = await openai_provider.generate_text(
                prompt="测试提示",
                context="测试上下文"
            )

            assert result == "生成的文本内容"
            mock_client.chat.completions.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_text_api_error(self, openai_provider):
        """测试 API 错误处理"""
        with patch('openai.AsyncOpenAI') as mock_openai:
            mock_client = AsyncMock()
            mock_client.chat.completions.create.side_effect = Exception("API Error")
            mock_openai.return_value = mock_client

            with pytest.raises(Exception, match="API Error"):
                await openai_provider.generate_text("测试提示")

    @pytest.mark.asyncio
    async def test_generate_text_with_parameters(self, openai_provider):
        """测试带参数的文本生成"""
        with patch('openai.AsyncOpenAI') as mock_openai:
            mock_response = MagicMock()
            mock_response.choices = [
                MagicMock(message=MagicMock(content="高温度生成的文本"))
            ]
            mock_response.usage = MagicMock(
                prompt_tokens=100,
                completion_tokens=50,
                total_tokens=150
            )

            mock_client = AsyncMock()
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            result = await openai_provider.generate_text(
                prompt="测试提示",
                temperature=0.9,
                max_tokens=1000
            )

            assert result == "高温度生成的文本"

            # 验证参数传递
            call_args = mock_client.chat.completions.create.call_args
            assert call_args.kwargs["temperature"] == 0.9
            assert call_args.kwargs["max_tokens"] == 1000

    @pytest.mark.asyncio
    async def test_health_check_success(self, openai_provider):
        """测试健康检查成功"""
        with patch('openai.AsyncOpenAI') as mock_openai:
            mock_response = MagicMock()
            mock_response.choices = [
                MagicMock(message=MagicMock(content="OK"))
            ]

            mock_client = AsyncMock()
            mock_client.chat.completions.create.return_value = mock_response
            mock_openai.return_value = mock_client

            result = await openai_provider.health_check()
            assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self, openai_provider):
        """测试健康检查失败"""
        with patch('openai.AsyncOpenAI') as mock_openai:
            mock_client = AsyncMock()
            mock_client.chat.completions.create.side_effect = Exception("Connection failed")
            mock_openai.return_value = mock_client

            result = await openai_provider.health_check()
            assert result is False

    @pytest.mark.asyncio
    async def test_estimate_cost(self, openai_provider):
        """测试成本估算"""
        # 测试输入成本
        input_cost = await openai_provider.estimate_cost(
            usage_type="input",
            token_count=1000
        )
        assert input_cost > 0

        # 测试输出成本
        output_cost = await openai_provider.estimate_cost(
            usage_type="output",
            token_count=1000
        )
        assert output_cost > 0
        assert output_cost > input_cost  # 输出通常比输入贵

    @pytest.mark.asyncio
    async def test_estimate_cost_invalid_type(self, openai_provider):
        """测试无效的成本估算类型"""
        with pytest.raises(ValueError, match="不支持的使用类型"):
            await openai_provider.estimate_cost(
                usage_type="invalid",
                token_count=1000
            )


class TestGeminiProvider:
    """Gemini 提供商测试类"""

    @pytest.fixture
    def gemini_provider(self):
        """Gemini 提供商实例"""
        return GeminiProvider()

    @pytest.mark.asyncio
    async def test_generate_text_success(self, gemini_provider):
        """测试成功生成文本"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            # 模拟 Gemini 响应
            mock_response = MagicMock()
            mock_response.text = "Gemini 生成的文本内容"
            mock_response.usage_metadata = MagicMock(
                prompt_token_count=100,
                candidates_token_count=50,
                total_token_count=150
            )

            mock_model = AsyncMock()
            mock_model.generate_content_async.return_value = mock_response
            mock_model_class.return_value = mock_model

            result = await gemini_provider.generate_text(
                prompt="测试提示",
                context="测试上下文"
            )

            assert result == "Gemini 生成的文本内容"
            mock_model.generate_content_async.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_text_api_error(self, gemini_provider):
        """测试 API 错误处理"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            mock_model = AsyncMock()
            mock_model.generate_content_async.side_effect = Exception("Gemini API Error")
            mock_model_class.return_value = mock_model

            with pytest.raises(Exception, match="Gemini API Error"):
                await gemini_provider.generate_text("测试提示")

    @pytest.mark.asyncio
    async def test_generate_text_with_system_instruction(self, gemini_provider):
        """测试带系统指令的文本生成"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            mock_response = MagicMock()
            mock_response.text = "按系统指令生成的内容"

            mock_model = AsyncMock()
            mock_model.generate_content_async.return_value = mock_response
            mock_model_class.return_value = mock_model

            result = await gemini_provider.generate_text(
                prompt="测试提示",
                system_instruction="你是一个专业的内容生成助手"
            )

            assert result == "按系统指令生成的内容"

    @pytest.mark.asyncio
    async def test_health_check_success(self, gemini_provider):
        """测试健康检查成功"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            mock_response = MagicMock()
            mock_response.text = "OK"

            mock_model = AsyncMock()
            mock_model.generate_content_async.return_value = mock_response
            mock_model_class.return_value = mock_model

            result = await gemini_provider.health_check()
            assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self, gemini_provider):
        """测试健康检查失败"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            mock_model = AsyncMock()
            mock_model.generate_content_async.side_effect = Exception("Health check failed")
            mock_model_class.return_value = mock_model

            result = await gemini_provider.health_check()
            assert result is False

    @pytest.mark.asyncio
    async def test_estimate_cost(self, gemini_provider):
        """测试成本估算"""
        # 测试输入成本
        input_cost = await gemini_provider.estimate_cost(
            usage_type="input",
            token_count=1000
        )
        assert input_cost >= 0  # Gemini 可能免费或收费

        # 测试输出成本
        output_cost = await gemini_provider.estimate_cost(
            usage_type="output",
            token_count=1000
        )
        assert output_cost >= 0

    @pytest.mark.asyncio
    async def test_estimate_cost_invalid_type(self, gemini_provider):
        """测试无效的成本估算类型"""
        with pytest.raises(ValueError, match="不支持的使用类型"):
            await gemini_provider.estimate_cost(
                usage_type="invalid",
                token_count=1000
            )

    @pytest.mark.asyncio
    async def test_safety_settings(self, gemini_provider):
        """测试安全设置"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            mock_response = MagicMock()
            mock_response.text = "安全的内容"

            mock_model = AsyncMock()
            mock_model.generate_content_async.return_value = mock_response
            mock_model_class.return_value = mock_model

            await gemini_provider.generate_text("测试安全内容生成")

            # 验证安全设置被应用
            call_args = mock_model_class.call_args
            assert "safety_settings" in call_args.kwargs

    @pytest.mark.asyncio
    async def test_generation_config(self, gemini_provider):
        """测试生成配置"""
        with patch('google.generativeai.GenerativeModel') as mock_model_class:
            mock_response = MagicMock()
            mock_response.text = "配置生成的内容"

            mock_model = AsyncMock()
            mock_model.generate_content_async.return_value = mock_response
            mock_model_class.return_value = mock_model

            await gemini_provider.generate_text(
                prompt="测试提示",
                temperature=0.8,
                max_tokens=2000
            )

            # 验证生成配置
            call_args = mock_model.generate_content_async.call_args
            assert "generation_config" in call_args.kwargs