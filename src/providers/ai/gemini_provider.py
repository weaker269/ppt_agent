"""
Google Gemini 提供商实现

使用 Google Gemini 模型提供 AI 服务，包括文档解析、内容生成和质量评估。
"""

import json
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime

try:
    import google.generativeai as genai
    from google.generativeai.types import HarmCategory, HarmBlockThreshold
except ImportError:
    genai = None

from src.providers.ai.base_provider import BaseAIProvider
from src.interfaces.ai_provider import (
    DocumentSection,
    SlideContent,
    QualityScore,
    ProcessingStage,
    APIError,
    RateLimitError,
    ConfigurationError
)
from src.config.logging import worker_logger


class GeminiProvider(BaseAIProvider):
    """Google Gemini 提供商实现"""

    def __init__(self, **config):
        super().__init__(**config)
        self.provider_name = "gemini"

        if genai is None:
            raise ConfigurationError(
                "Google GenerativeAI library not installed. Please install with: pip install google-generativeai",
                self.provider_name,
                ProcessingStage.DOCUMENT_PARSING
            )

        self.api_key = config.get('api_key')
        self.model_name = config.get('model', 'gemini-pro')
        self.temperature = config.get('temperature', 0.3)
        self.max_output_tokens = config.get('max_tokens', 4000)

        if not self.api_key:
            raise ConfigurationError(
                "Gemini API key is required",
                self.provider_name,
                ProcessingStage.DOCUMENT_PARSING
            )

        # 配置 Gemini
        genai.configure(api_key=self.api_key)

        # 初始化模型
        generation_config = {
            "temperature": self.temperature,
            "max_output_tokens": self.max_output_tokens,
        }

        safety_settings = {
            HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        }

        self.model = genai.GenerativeModel(
            model_name=self.model_name,
            generation_config=generation_config,
            safety_settings=safety_settings
        )

        # 模型定价（每1M tokens的价格，美元）
        self.pricing = {
            'gemini-pro': {'input': 0.5, 'output': 1.5},
            'gemini-1.5-pro': {'input': 3.5, 'output': 10.5},
            'gemini-1.5-flash': {'input': 0.075, 'output': 0.3},
        }

    async def parse_document_structure(self, content: str, filename: str) -> List[DocumentSection]:
        """使用 Gemini 解析文档结构"""
        try:
            prompt = f"""
请分析以下文档内容，将其分解为逻辑清晰的章节结构。每个章节应该包含足够的内容来生成一张有意义的幻灯片。

文档文件名：{filename}

要求：
1. 识别文档的主要主题和子主题
2. 为每个章节提供清晰的标题
3. 确保每个章节内容长度适中（100-500字）
4. 保持逻辑层级关系
5. 返回JSON格式，包含title、content、level、parent_section字段

文档内容：
{content}

请返回JSON格式的章节列表，格式如下：
[
  {{
    "title": "章节标题",
    "content": "章节内容",
    "level": 1,
    "parent_section": null
  }}
]
"""

            response = await self._make_api_call(
                prompt=prompt,
                stage=ProcessingStage.DOCUMENT_PARSING
            )

            # 解析响应
            sections_data = self._extract_json_from_response(response)
            sections = []

            for i, section_data in enumerate(sections_data):
                section = DocumentSection(
                    title=section_data.get('title', f'章节 {i+1}'),
                    content=section_data.get('content', ''),
                    level=section_data.get('level', 1),
                    order=i,
                    parent_section=section_data.get('parent_section'),
                    subsections=section_data.get('subsections', [])
                )
                sections.append(section)

            # 如果没有有效章节，使用基础解析
            if not sections:
                return self._parse_markdown_structure(content)

            return sections

        except Exception as e:
            worker_logger.warning(
                f"Gemini 文档解析失败，使用基础解析: {e}",
                extra={"provider": self.provider_name}
            )
            return self._parse_markdown_structure(content)

    async def generate_slide_content(
        self,
        section: DocumentSection,
        context: Dict[str, Any]
    ) -> SlideContent:
        """生成幻灯片内容"""
        try:
            prompt = f"""
基于以下章节内容，生成一张专业的幻灯片。

章节信息：
标题：{section.title}
内容：{section.content}
层级：{section.level}

上下文信息：
- 文档文件名：{context.get('document_filename', '')}
- 总章节数：{context.get('total_sections', 0)}
- 当前章节索引：{context.get('current_section_index', 0)}
- 目标受众：{context.get('target_audience', 'professional')}
- 演示风格：{context.get('presentation_style', 'informative')}

要求：
1. 创建一个清晰、吸引人的幻灯片标题
2. 生成3-6个要点，每个要点简洁明了（15-50字）
3. 为演讲者提供详细的讲解备注
4. 确保内容与原文高度相关
5. 保持专业性和逻辑性

请返回JSON格式：
{{
  "title": "幻灯片标题",
  "bullet_points": ["要点1", "要点2", "要点3"],
  "speaker_notes": "演讲者备注内容"
}}
"""

            response = await self._make_api_call(
                prompt=prompt,
                stage=ProcessingStage.CONTENT_GENERATION
            )

            # 解析响应
            slide_data = self._extract_json_from_response(response)

            slide_content = SlideContent(
                title=slide_data.get('title', section.title),
                bullet_points=slide_data.get('bullet_points', []),
                speaker_notes=slide_data.get('speaker_notes', ''),
                slide_number=context.get('current_section_index', 0) + 1,
                section_reference=section.title
            )

            return slide_content

        except Exception as e:
            self._handle_api_error(e, ProcessingStage.CONTENT_GENERATION)

    async def evaluate_slide_quality(
        self,
        slide_content: SlideContent,
        original_section: DocumentSection,
        quality_threshold: float = 0.8
    ) -> QualityScore:
        """评估幻灯片质量"""
        try:
            prompt = f"""
请评估以下幻灯片的质量，基于原始章节内容进行评分。

原始章节：
标题：{original_section.title}
内容：{original_section.content}

生成的幻灯片：
标题：{slide_content.title}
要点：{slide_content.bullet_points}
演讲备注：{slide_content.speaker_notes}

评估标准（每项0-1分）：
1. 准确性：内容与原文的相关性和准确性
2. 连贯性：逻辑结构和信息组织
3. 清晰度：表达的简洁性和易理解性
4. 完整性：关键信息的覆盖程度

请返回JSON格式的评分：
{{
  "accuracy_score": 0.85,
  "coherence_score": 0.90,
  "clarity_score": 0.80,
  "completeness_score": 0.88,
  "overall_score": 0.86,
  "feedback": "具体反馈意见",
  "suggestions": ["改进建议1", "改进建议2"]
}}
"""

            response = await self._make_api_call(
                prompt=prompt,
                stage=ProcessingStage.QUALITY_EVALUATION
            )

            # 解析响应
            quality_data = self._extract_json_from_response(response)

            overall_score = quality_data.get('overall_score', 0.7)

            quality_score = QualityScore(
                overall_score=overall_score,
                accuracy_score=quality_data.get('accuracy_score', 0.7),
                coherence_score=quality_data.get('coherence_score', 0.7),
                clarity_score=quality_data.get('clarity_score', 0.7),
                completeness_score=quality_data.get('completeness_score', 0.7),
                feedback=quality_data.get('feedback', ''),
                passed=overall_score >= quality_threshold,
                suggestions=quality_data.get('suggestions', [])
            )

            return quality_score

        except Exception as e:
            worker_logger.warning(
                f"Gemini 质量评估失败，使用基础评估: {e}",
                extra={"provider": self.provider_name}
            )
            return self._calculate_quality_score(slide_content, original_section)

    async def optimize_slide_content(
        self,
        slide_content: SlideContent,
        quality_score: QualityScore,
        original_section: DocumentSection
    ) -> SlideContent:
        """基于质量反馈优化幻灯片内容"""
        try:
            prompt = f"""
基于质量评估反馈，优化以下幻灯片内容。

当前幻灯片：
标题：{slide_content.title}
要点：{slide_content.bullet_points}
演讲备注：{slide_content.speaker_notes}

质量评估反馈：
整体评分：{quality_score.overall_score}
反馈意见：{quality_score.feedback}
改进建议：{quality_score.suggestions}

原始章节内容：
{original_section.content}

请基于反馈进行优化，重点关注：
1. 提高内容准确性和相关性
2. 改善逻辑结构和连贯性
3. 增强表达的清晰度
4. 确保关键信息完整覆盖

请返回优化后的JSON格式：
{{
  "title": "优化后的标题",
  "bullet_points": ["优化后的要点1", "要点2", "要点3"],
  "speaker_notes": "优化后的演讲备注"
}}
"""

            response = await self._make_api_call(
                prompt=prompt,
                stage=ProcessingStage.CONTENT_OPTIMIZATION
            )

            # 解析响应
            optimized_data = self._extract_json_from_response(response)

            optimized_content = SlideContent(
                title=optimized_data.get('title', slide_content.title),
                bullet_points=optimized_data.get('bullet_points', slide_content.bullet_points),
                speaker_notes=optimized_data.get('speaker_notes', slide_content.speaker_notes),
                slide_number=slide_content.slide_number,
                section_reference=slide_content.section_reference
            )

            return optimized_content

        except Exception as e:
            worker_logger.warning(
                f"Gemini 内容优化失败，返回原内容: {e}",
                extra={"provider": self.provider_name}
            )
            return slide_content

    async def generate_speaker_script(
        self,
        slides: List[SlideContent],
        document_context: Dict[str, Any]
    ) -> str:
        """生成演讲者讲稿"""
        try:
            slides_text = []
            for slide in slides:
                slide_text = f"""
幻灯片 {slide.slide_number}：{slide.title}
要点：{', '.join(slide.bullet_points)}
备注：{slide.speaker_notes}
"""
                slides_text.append(slide_text)

            prompt = f"""
基于以下幻灯片内容，生成一份完整的演讲者讲稿。

文档信息：
- 文件名：{document_context.get('filename', '')}
- 总幻灯片数：{len(slides)}

幻灯片内容：
{''.join(slides_text)}

要求：
1. 创建自然流畅的演讲稿
2. 包含开场白和结束语
3. 在幻灯片之间添加自然的过渡
4. 保持专业性和吸引力
5. 时长控制在10-15分钟

请生成完整的演讲稿，包含段落标记和过渡提示。
"""

            response = await self._make_api_call(
                prompt=prompt,
                stage=ProcessingStage.CONTENT_GENERATION
            )

            return response.strip()

        except Exception as e:
            self._handle_api_error(e, ProcessingStage.CONTENT_GENERATION)

    async def _make_api_call(self, prompt: str, stage: ProcessingStage) -> str:
        """统一的 API 调用方法"""
        try:
            # 估算成本
            estimated_tokens = len(prompt) // 4  # 粗略估算
            estimated_cost = self._estimate_api_cost(estimated_tokens)

            worker_logger.info(
                f"发起 Gemini API 调用",
                extra={
                    "provider": self.provider_name,
                    "model": self.model_name,
                    "estimated_tokens": estimated_tokens,
                    "estimated_cost": estimated_cost
                }
            )

            # 异步生成内容
            response = await asyncio.to_thread(
                self.model.generate_content,
                prompt
            )

            if not response.text:
                raise APIError(
                    "Gemini API 返回空响应",
                    self.provider_name,
                    None,
                    stage
                )

            # 计算实际成本（Gemini 暂时无法获取精确token使用量）
            actual_cost = estimated_cost
            self._track_request(actual_cost)

            worker_logger.info(
                f"Gemini API 调用成功",
                extra={
                    "provider": self.provider_name,
                    "estimated_cost": actual_cost
                }
            )

            return response.text

        except Exception as e:
            self._handle_api_error(e, stage)

    def _extract_json_from_response(self, response: str) -> Dict[str, Any]:
        """从响应中提取JSON数据"""
        try:
            # 尝试直接解析
            return json.loads(response)
        except json.JSONDecodeError:
            # 尝试提取JSON代码块
            import re
            json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(1))

            # 尝试查找JSON对象或数组
            json_match = re.search(r'[\{\[].*[\}\]]', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(0))

            raise ValueError(f"无法从响应中提取有效的JSON: {response}")

    def _estimate_api_cost(self, estimated_tokens: int) -> float:
        """估算API调用成本"""
        pricing = self.pricing.get(self.model_name, self.pricing['gemini-pro'])
        # Gemini 按每百万tokens计费
        input_cost = (estimated_tokens / 1_000_000) * pricing['input']
        output_cost = (self.max_output_tokens / 1_000_000) * pricing['output']
        return input_cost + output_cost

    async def check_health(self) -> bool:
        """检查提供商健康状态"""
        try:
            response = await asyncio.to_thread(
                self.model.generate_content,
                "Hello, please respond with 'OK'"
            )
            return bool(response.text and 'OK' in response.text)
        except Exception as e:
            worker_logger.error(
                f"Gemini 健康检查失败: {e}",
                extra={"provider": self.provider_name}
            )
            return False