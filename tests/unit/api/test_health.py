"""
健康检查 API 单元测试
"""

import pytest
from unittest.mock import patch, AsyncMock
from fastapi import status


class TestHealthAPI:
    """健康检查 API 测试类"""

    @patch('src.factories.AIProviderFactory.health_check_all')
    @patch('src.factories.TTSProviderFactory.health_check_all')
    def test_detailed_health_check_all_healthy(self, mock_tts_health, mock_ai_health, test_client):
        """测试所有服务健康的详细健康检查"""
        # 模拟所有提供商健康
        mock_ai_health.return_value = {
            "openai": True,
            "gemini": True
        }
        mock_tts_health.return_value = {
            "openai": True,
            "elevenlabs": True
        }

        response = test_client.get("/api/v1/health")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data["status"] == "healthy"
        assert data["ai_providers"]["openai"]["status"] == "healthy"
        assert data["ai_providers"]["gemini"]["status"] == "healthy"
        assert data["tts_providers"]["openai"]["status"] == "healthy"
        assert data["tts_providers"]["elevenlabs"]["status"] == "healthy"
        assert "timestamp" in data
        assert "uptime" in data

    @patch('src.factories.AIProviderFactory.health_check_all')
    @patch('src.factories.TTSProviderFactory.health_check_all')
    def test_detailed_health_check_partial_failure(self, mock_tts_health, mock_ai_health, test_client):
        """测试部分服务不健康的详细健康检查"""
        # 模拟部分提供商不健康
        mock_ai_health.return_value = {
            "openai": True,
            "gemini": False  # Gemini 不健康
        }
        mock_tts_health.return_value = {
            "openai": False,  # OpenAI TTS 不健康
            "elevenlabs": True
        }

        response = test_client.get("/api/v1/health")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data["status"] == "degraded"
        assert data["ai_providers"]["openai"]["status"] == "healthy"
        assert data["ai_providers"]["gemini"]["status"] == "unhealthy"
        assert data["tts_providers"]["openai"]["status"] == "unhealthy"
        assert data["tts_providers"]["elevenlabs"]["status"] == "healthy"

    @patch('src.factories.AIProviderFactory.health_check_all')
    @patch('src.factories.TTSProviderFactory.health_check_all')
    def test_detailed_health_check_all_unhealthy(self, mock_tts_health, mock_ai_health, test_client):
        """测试所有服务不健康的详细健康检查"""
        # 模拟所有提供商不健康
        mock_ai_health.return_value = {
            "openai": False,
            "gemini": False
        }
        mock_tts_health.return_value = {
            "openai": False,
            "elevenlabs": False
        }

        response = test_client.get("/api/v1/health")

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.json()

        assert data["status"] == "unhealthy"
        assert data["ai_providers"]["openai"]["status"] == "unhealthy"
        assert data["ai_providers"]["gemini"]["status"] == "unhealthy"
        assert data["tts_providers"]["openai"]["status"] == "unhealthy"
        assert data["tts_providers"]["elevenlabs"]["status"] == "unhealthy"

    @patch('src.factories.AIProviderFactory.health_check_all')
    @patch('src.factories.TTSProviderFactory.health_check_all')
    def test_health_check_with_exception(self, mock_tts_health, mock_ai_health, test_client):
        """测试健康检查过程中发生异常"""
        # 模拟 AI 提供商检查异常
        mock_ai_health.side_effect = Exception("AI health check failed")
        mock_tts_health.return_value = {
            "openai": True,
            "elevenlabs": True
        }

        response = test_client.get("/api/v1/health")

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.json()
        assert data["status"] == "unhealthy"

    def test_readiness_check_healthy(self, test_client):
        """测试就绪状态检查 - 健康状态"""
        with patch('src.api.v1.health.check_dependencies') as mock_check:
            mock_check.return_value = True

            response = test_client.get("/api/v1/health/ready")

            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            assert data["ready"] is True
            assert data["status"] == "ready"

    def test_readiness_check_not_ready(self, test_client):
        """测试就绪状态检查 - 未就绪状态"""
        with patch('src.api.v1.health.check_dependencies') as mock_check:
            mock_check.return_value = False

            response = test_client.get("/api/v1/health/ready")

            assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
            data = response.json()
            assert data["ready"] is False
            assert data["status"] == "not_ready"

    def test_liveness_check(self, test_client):
        """测试存活状态检查"""
        response = test_client.get("/api/v1/health/live")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["alive"] is True
        assert data["status"] == "alive"
        assert "timestamp" in data

    @patch('src.factories.AIProviderFactory.get_available_providers')
    @patch('src.factories.TTSProviderFactory.get_available_providers')
    def test_dependencies_check_success(self, mock_tts_providers, mock_ai_providers, test_client):
        """测试依赖检查成功"""
        mock_ai_providers.return_value = ["openai", "gemini"]
        mock_tts_providers.return_value = ["openai", "elevenlabs"]

        response = test_client.get("/api/v1/health/dependencies")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "ai_providers" in data
        assert "tts_providers" in data
        assert "redis" in data
        assert data["status"] == "healthy"

    @patch('src.factories.AIProviderFactory.get_available_providers')
    @patch('src.factories.TTSProviderFactory.get_available_providers')
    def test_dependencies_check_failure(self, mock_tts_providers, mock_ai_providers, test_client):
        """测试依赖检查失败"""
        mock_ai_providers.return_value = []  # 没有可用的 AI 提供商
        mock_tts_providers.return_value = ["elevenlabs"]

        response = test_client.get("/api/v1/health/dependencies")

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.json()
        assert data["status"] == "unhealthy"


class TestHealthHelpers:
    """健康检查辅助函数测试"""

    @pytest.mark.asyncio
    async def test_check_redis_connection_success(self):
        """测试 Redis 连接检查成功"""
        from src.api.v1.health import check_redis_connection

        with patch('src.config.database.redis_client') as mock_redis:
            mock_redis.ping.return_value = True

            result = await check_redis_connection()
            assert result is True

    @pytest.mark.asyncio
    async def test_check_redis_connection_failure(self):
        """测试 Redis 连接检查失败"""
        from src.api.v1.health import check_redis_connection

        with patch('src.config.database.redis_client') as mock_redis:
            mock_redis.ping.side_effect = Exception("Connection failed")

            result = await check_redis_connection()
            assert result is False

    def test_check_dependencies_all_available(self):
        """测试检查依赖 - 所有依赖可用"""
        from src.api.v1.health import check_dependencies

        with patch('src.factories.AIProviderFactory.get_available_providers') as mock_ai:
            with patch('src.factories.TTSProviderFactory.get_available_providers') as mock_tts:
                mock_ai.return_value = ["openai", "gemini"]
                mock_tts.return_value = ["openai", "elevenlabs"]

                result = check_dependencies()
                assert result is True

    def test_check_dependencies_missing_providers(self):
        """测试检查依赖 - 缺少提供商"""
        from src.api.v1.health import check_dependencies

        with patch('src.factories.AIProviderFactory.get_available_providers') as mock_ai:
            with patch('src.factories.TTSProviderFactory.get_available_providers') as mock_tts:
                mock_ai.return_value = []  # 没有 AI 提供商
                mock_tts.return_value = ["elevenlabs"]

                result = check_dependencies()
                assert result is False