"""
文档处理服务

提供文档解析、结构分析和预处理相关的业务逻辑。
"""

import asyncio
import mimetypes
import hashlib
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
from pathlib import Path

from src.interfaces.ai_provider import DocumentSection
from src.factories.ai_factory import AIProviderRouter
from src.config.logging import worker_logger
from src.config.settings import settings


class DocumentService:
    """文档处理服务类"""

    def __init__(self):
        self.ai_router = AIProviderRouter()
        self.supported_formats = {
            '.txt': 'text/plain',
            '.md': 'text/markdown',
            '.markdown': 'text/markdown',
            '.rtf': 'application/rtf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        }

    async def process_document(
        self,
        content: str,
        filename: str,
        file_type: str = None,
        options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        处理文档内容

        Args:
            content: 文档内容
            filename: 文件名
            file_type: 文件类型（MIME类型）
            options: 处理选项

        Returns:
            Dict[str, Any]: 处理结果
        """
        options = options or {}

        try:
            worker_logger.info(
                f"开始处理文档: {filename}",
                extra={
                    "filename": filename,
                    "content_length": len(content),
                    "file_type": file_type
                }
            )

            # 检测和验证文件类型
            detected_type = self._detect_file_type(filename, content)
            if file_type and file_type != detected_type:
                worker_logger.warning(
                    f"文件类型不匹配: 声明={file_type}, 检测={detected_type}",
                    extra={"filename": filename}
                )

            # 预处理文档内容
            processed_content = await self._preprocess_content(content, detected_type)

            # 生成文档指纹
            document_hash = self._generate_document_hash(processed_content)

            # 基础文档分析
            analysis = await self._analyze_document_structure(
                processed_content,
                filename,
                options
            )

            # 解析文档章节
            sections = await self._parse_document_sections(
                processed_content,
                filename,
                options
            )

            # 优化章节结构
            optimized_sections = await self._optimize_sections(sections, options)

            # 计算预估信息
            estimates = self._calculate_estimates(optimized_sections, processed_content)

            result = {
                'document_info': {
                    'filename': filename,
                    'file_type': detected_type,
                    'original_size': len(content),
                    'processed_size': len(processed_content),
                    'document_hash': document_hash,
                    'processed_at': datetime.now().isoformat()
                },
                'content_analysis': analysis,
                'sections': [self._section_to_dict(section) for section in optimized_sections],
                'estimates': estimates,
                'processing_options': options
            }

            worker_logger.info(
                f"文档处理完成: {filename}",
                extra={
                    "filename": filename,
                    "sections_count": len(optimized_sections),
                    "estimated_slides": estimates['estimated_slides']
                }
            )

            return result

        except Exception as e:
            worker_logger.error(
                f"文档处理失败: {filename}",
                extra={
                    "filename": filename,
                    "error": str(e)
                }
            )
            raise

    async def validate_document_structure(
        self,
        sections: List[Dict[str, Any]],
        validation_rules: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        验证文档结构

        Args:
            sections: 章节列表
            validation_rules: 验证规则

        Returns:
            Dict[str, Any]: 验证结果
        """
        validation_rules = validation_rules or self._get_default_validation_rules()

        issues = []
        warnings = []
        statistics = {
            'total_sections': len(sections),
            'empty_sections': 0,
            'short_sections': 0,
            'long_sections': 0,
            'level_distribution': {},
            'total_content_length': 0
        }

        for i, section in enumerate(sections):
            content_length = len(section.get('content', '').strip())
            level = section.get('level', 1)

            # 统计信息
            statistics['total_content_length'] += content_length
            statistics['level_distribution'][level] = statistics['level_distribution'].get(level, 0) + 1

            # 验证空章节
            if content_length == 0:
                statistics['empty_sections'] += 1
                issues.append({
                    'type': 'empty_section',
                    'section_index': i,
                    'section_title': section.get('title', ''),
                    'message': '章节内容为空'
                })

            # 验证过短章节
            elif content_length < validation_rules.get('min_section_length', 50):
                statistics['short_sections'] += 1
                warnings.append({
                    'type': 'short_section',
                    'section_index': i,
                    'section_title': section.get('title', ''),
                    'content_length': content_length,
                    'message': f'章节内容过短（{content_length}字符）'
                })

            # 验证过长章节
            elif content_length > validation_rules.get('max_section_length', 2000):
                statistics['long_sections'] += 1
                warnings.append({
                    'type': 'long_section',
                    'section_index': i,
                    'section_title': section.get('title', ''),
                    'content_length': content_length,
                    'message': f'章节内容过长（{content_length}字符），可能需要拆分'
                })

            # 验证标题
            title = section.get('title', '').strip()
            if not title:
                issues.append({
                    'type': 'missing_title',
                    'section_index': i,
                    'message': '章节缺少标题'
                })
            elif len(title) > validation_rules.get('max_title_length', 100):
                warnings.append({
                    'type': 'long_title',
                    'section_index': i,
                    'section_title': title,
                    'title_length': len(title),
                    'message': f'章节标题过长（{len(title)}字符）'
                })

        # 验证整体结构
        if statistics['total_sections'] == 0:
            issues.append({
                'type': 'no_sections',
                'message': '文档没有识别到任何章节'
            })
        elif statistics['total_sections'] > validation_rules.get('max_sections', 50):
            warnings.append({
                'type': 'too_many_sections',
                'section_count': statistics['total_sections'],
                'message': f'章节数量过多（{statistics["total_sections"]}个），可能影响演示效果'
            })

        # 计算质量评分
        quality_score = self._calculate_structure_quality_score(statistics, issues, warnings)

        return {
            'is_valid': len(issues) == 0,
            'quality_score': quality_score,
            'issues': issues,
            'warnings': warnings,
            'statistics': statistics,
            'validation_rules': validation_rules,
            'validated_at': datetime.now().isoformat()
        }

    async def extract_key_information(
        self,
        content: str,
        extraction_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        提取文档关键信息

        Args:
            content: 文档内容
            extraction_options: 提取选项

        Returns:
            Dict[str, Any]: 提取的关键信息
        """
        extraction_options = extraction_options or {}

        try:
            # 使用AI提取关键信息
            key_info = await self.ai_router.execute_with_fallback(
                'extract_key_information',
                content,
                extraction_options
            )

            # 如果AI提取失败，使用基础方法
            if not key_info:
                key_info = self._extract_basic_information(content)

            return {
                'key_information': key_info,
                'extraction_method': 'ai_enhanced' if key_info else 'basic',
                'extracted_at': datetime.now().isoformat()
            }

        except Exception as e:
            worker_logger.warning(f"AI关键信息提取失败，使用基础方法: {e}")
            basic_info = self._extract_basic_information(content)
            return {
                'key_information': basic_info,
                'extraction_method': 'basic_fallback',
                'extracted_at': datetime.now().isoformat()
            }

    def _detect_file_type(self, filename: str, content: str) -> str:
        """检测文件类型"""
        # 首先根据文件扩展名判断
        file_path = Path(filename)
        extension = file_path.suffix.lower()

        if extension in self.supported_formats:
            return self.supported_formats[extension]

        # 使用mimetypes库
        mime_type, _ = mimetypes.guess_type(filename)
        if mime_type:
            return mime_type

        # 基于内容的简单检测
        if content.startswith('# ') or '## ' in content:
            return 'text/markdown'

        # 默认为纯文本
        return 'text/plain'

    async def _preprocess_content(self, content: str, file_type: str) -> str:
        """预处理文档内容"""
        # 清理内容
        processed = content.strip()

        # 统一换行符
        processed = processed.replace('\r\n', '\n').replace('\r', '\n')

        # 移除过多的空行
        lines = processed.split('\n')
        cleaned_lines = []
        empty_line_count = 0

        for line in lines:
            if line.strip():
                cleaned_lines.append(line)
                empty_line_count = 0
            else:
                empty_line_count += 1
                if empty_line_count <= 2:  # 最多保留2个连续空行
                    cleaned_lines.append(line)

        processed = '\n'.join(cleaned_lines)

        # 根据文件类型进行特定处理
        if file_type == 'text/markdown':
            processed = self._preprocess_markdown(processed)
        elif file_type in ['application/msword', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document']:
            processed = self._preprocess_word_content(processed)

        return processed

    def _preprocess_markdown(self, content: str) -> str:
        """预处理Markdown内容"""
        lines = content.split('\n')
        processed_lines = []

        for line in lines:
            # 标准化标题格式
            if line.strip().startswith('#'):
                # 确保#后面有空格
                line = line.strip()
                level = 0
                while level < len(line) and line[level] == '#':
                    level += 1
                if level < len(line) and line[level] != ' ':
                    line = '#' * level + ' ' + line[level:]
                processed_lines.append(line)
            else:
                processed_lines.append(line)

        return '\n'.join(processed_lines)

    def _preprocess_word_content(self, content: str) -> str:
        """预处理Word文档内容"""
        # 这里可以添加特定的Word文档处理逻辑
        # 例如：移除特殊格式字符、处理表格等
        return content

    async def _analyze_document_structure(
        self,
        content: str,
        filename: str,
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """分析文档结构"""
        analysis = {
            'total_length': len(content),
            'line_count': len(content.split('\n')),
            'word_count': len(content.split()),
            'paragraph_count': len([p for p in content.split('\n\n') if p.strip()]),
            'language': self._detect_language(content),
            'complexity_score': self._calculate_complexity_score(content),
            'readability_score': self._calculate_readability_score(content),
            'structure_type': self._detect_structure_type(content)
        }

        return analysis

    async def _parse_document_sections(
        self,
        content: str,
        filename: str,
        options: Dict[str, Any]
    ) -> List[DocumentSection]:
        """解析文档章节"""
        try:
            # 尝试使用AI解析
            sections = await self.ai_router.execute_with_fallback(
                'parse_document_structure',
                content,
                filename
            )

            if sections and len(sections) > 0:
                worker_logger.info(f"AI解析成功，识别到 {len(sections)} 个章节")
                return sections

        except Exception as e:
            worker_logger.warning(f"AI解析失败，使用基础解析: {e}")

        # 基础解析作为后备
        return self._parse_sections_basic(content)

    def _parse_sections_basic(self, content: str) -> List[DocumentSection]:
        """基础章节解析"""
        sections = []
        lines = content.split('\n')
        current_section = None
        current_content = []

        for line in lines:
            line = line.strip()

            # 检测标题（支持Markdown格式和数字编号）
            if self._is_heading_line(line):
                # 保存前一个章节
                if current_section:
                    current_section.content = '\n'.join(current_content).strip()
                    sections.append(current_section)
                    current_content = []

                # 创建新章节
                level = self._get_heading_level(line)
                title = self._extract_title(line)

                current_section = DocumentSection(
                    title=title,
                    content='',
                    level=level,
                    order=len(sections),
                    parent_section=self._find_parent_section_title(sections, level),
                    subsections=[]
                )
            else:
                # 添加到当前章节内容
                if line:
                    current_content.append(line)

        # 保存最后一个章节
        if current_section:
            current_section.content = '\n'.join(current_content).strip()
            sections.append(current_section)

        # 如果没有识别到章节，将整个文档作为一个章节
        if not sections:
            sections.append(DocumentSection(
                title="文档内容",
                content=content.strip(),
                level=1,
                order=0,
                parent_section=None,
                subsections=[]
            ))

        return sections

    def _is_heading_line(self, line: str) -> bool:
        """判断是否为标题行"""
        if not line:
            return False

        # Markdown标题
        if line.startswith('#'):
            return True

        # 数字编号标题
        import re
        if re.match(r'^\d+\.?\s+.+', line):
            return True

        # 中文数字编号
        if re.match(r'^[一二三四五六七八九十]+[、．.]\s*.+', line):
            return True

        # 全大写标题（短于50字符）
        if line.isupper() and len(line) < 50 and not line.isdigit():
            return True

        return False

    def _get_heading_level(self, line: str) -> int:
        """获取标题级别"""
        # Markdown标题
        if line.startswith('#'):
            return min(6, len(line) - len(line.lstrip('#')))

        # 数字编号（1级标题）
        import re
        if re.match(r'^\d+\.?\s+.+', line):
            return 1

        # 中文数字编号（1级标题）
        if re.match(r'^[一二三四五六七八九十]+[、．.]\s*.+', line):
            return 1

        # 全大写标题（1级标题）
        if line.isupper():
            return 1

        return 1

    def _extract_title(self, line: str) -> str:
        """提取标题文本"""
        # 移除Markdown标记
        if line.startswith('#'):
            return line.lstrip('#').strip()

        # 移除编号
        import re
        # 数字编号
        match = re.match(r'^\d+\.?\s+(.+)', line)
        if match:
            return match.group(1).strip()

        # 中文数字编号
        match = re.match(r'^[一二三四五六七八九十]+[、．.]\s*(.+)', line)
        if match:
            return match.group(1).strip()

        return line.strip()

    def _find_parent_section_title(self, sections: List[DocumentSection], level: int) -> Optional[str]:
        """查找父级章节标题"""
        for section in reversed(sections):
            if section.level < level:
                return section.title
        return None

    async def _optimize_sections(
        self,
        sections: List[DocumentSection],
        options: Dict[str, Any]
    ) -> List[DocumentSection]:
        """优化章节结构"""
        optimized = []
        min_content_length = options.get('min_section_length', 100)
        max_content_length = options.get('max_section_length', 2000)

        temp_section = None

        for section in sections:
            content_length = len(section.content.strip())

            # 合并过短的章节
            if content_length < min_content_length and temp_section is not None:
                # 合并到前一个章节
                temp_section.content += f"\n\n{section.content}"
                if section.subsections:
                    temp_section.subsections.extend(section.subsections)
                worker_logger.debug(f"合并章节: {section.title} -> {temp_section.title}")
            else:
                if temp_section:
                    optimized.append(temp_section)

                # 拆分过长的章节
                if content_length > max_content_length:
                    split_sections = self._split_long_section(section, max_content_length)
                    optimized.extend(split_sections)
                    temp_section = None
                else:
                    temp_section = section

        if temp_section:
            optimized.append(temp_section)

        # 重新编号
        for i, section in enumerate(optimized):
            section.order = i

        return optimized

    def _split_long_section(self, section: DocumentSection, max_length: int) -> List[DocumentSection]:
        """拆分过长的章节"""
        content = section.content
        if len(content) <= max_length:
            return [section]

        # 按段落拆分
        paragraphs = content.split('\n\n')
        split_sections = []
        current_content = []
        current_length = 0
        part_number = 1

        for paragraph in paragraphs:
            paragraph_length = len(paragraph)

            if current_length + paragraph_length > max_length and current_content:
                # 创建新的分段
                split_section = DocumentSection(
                    title=f"{section.title} (第{part_number}部分)",
                    content='\n\n'.join(current_content).strip(),
                    level=section.level,
                    order=section.order,
                    parent_section=section.parent_section,
                    subsections=[]
                )
                split_sections.append(split_section)

                current_content = [paragraph]
                current_length = paragraph_length
                part_number += 1
            else:
                current_content.append(paragraph)
                current_length += paragraph_length

        # 添加最后一部分
        if current_content:
            split_section = DocumentSection(
                title=f"{section.title} (第{part_number}部分)" if part_number > 1 else section.title,
                content='\n\n'.join(current_content).strip(),
                level=section.level,
                order=section.order,
                parent_section=section.parent_section,
                subsections=[]
            )
            split_sections.append(split_section)

        return split_sections

    def _calculate_estimates(self, sections: List[DocumentSection], content: str) -> Dict[str, Any]:
        """计算预估信息"""
        total_words = len(content.split())
        total_chars = len(content)
        estimated_slides = len(sections)

        # 估算演示时长（每张幻灯片30-60秒）
        estimated_duration_min = estimated_slides * 30
        estimated_duration_max = estimated_slides * 60

        # 估算处理成本（基于内容长度和复杂度）
        complexity_factor = self._calculate_complexity_score(content)
        estimated_cost = (total_chars / 1000) * 0.02 * complexity_factor

        return {
            'total_words': total_words,
            'total_chars': total_chars,
            'estimated_slides': estimated_slides,
            'estimated_duration_seconds': {
                'min': estimated_duration_min,
                'max': estimated_duration_max,
                'average': (estimated_duration_min + estimated_duration_max) // 2
            },
            'estimated_cost_usd': round(estimated_cost, 4),
            'complexity_factor': complexity_factor
        }

    def _section_to_dict(self, section: DocumentSection) -> Dict[str, Any]:
        """将DocumentSection转换为字典"""
        return {
            'title': section.title,
            'content': section.content,
            'level': section.level,
            'order': section.order,
            'parent_section': section.parent_section,
            'subsections': section.subsections,
            'word_count': len(section.content.split()),
            'char_count': len(section.content)
        }

    def _generate_document_hash(self, content: str) -> str:
        """生成文档内容哈希"""
        return hashlib.md5(content.encode('utf-8')).hexdigest()

    def _detect_language(self, content: str) -> str:
        """检测文档语言"""
        # 简单的语言检测逻辑
        chinese_chars = sum(1 for char in content if '\u4e00' <= char <= '\u9fff')
        total_chars = len(content.replace(' ', '').replace('\n', ''))

        if total_chars > 0:
            chinese_ratio = chinese_chars / total_chars
            if chinese_ratio > 0.3:
                return 'zh-CN'

        return 'en-US'

    def _calculate_complexity_score(self, content: str) -> float:
        """计算内容复杂度评分"""
        # 基于多个因素计算复杂度
        factors = {
            'length': min(2.0, len(content) / 10000),  # 长度因子
            'structure': len(content.split('\n\n')) / 100,  # 结构复杂度
            'vocabulary': len(set(content.lower().split())) / 1000,  # 词汇复杂度
        }

        return max(0.5, min(2.0, sum(factors.values())))

    def _calculate_readability_score(self, content: str) -> float:
        """计算可读性评分"""
        # 简单的可读性评分
        sentences = len([s for s in content.split('.') if s.strip()])
        words = len(content.split())
        chars = len(content)

        if sentences == 0 or words == 0:
            return 0.5

        avg_sentence_length = words / sentences
        avg_word_length = chars / words

        # 简化的可读性公式
        readability = max(0, min(1, 1 - (avg_sentence_length - 15) / 30 - (avg_word_length - 5) / 10))
        return readability

    def _detect_structure_type(self, content: str) -> str:
        """检测文档结构类型"""
        # 检测是否有明确的标题结构
        heading_count = len([line for line in content.split('\n') if self._is_heading_line(line.strip())])

        if heading_count > 5:
            return 'hierarchical'
        elif heading_count > 0:
            return 'sectioned'
        else:
            return 'linear'

    def _extract_basic_information(self, content: str) -> Dict[str, Any]:
        """提取基础信息"""
        # 基础关键信息提取
        lines = content.split('\n')
        headings = [line.strip() for line in lines if self._is_heading_line(line.strip())]

        # 提取前几段作为摘要
        paragraphs = [p.strip() for p in content.split('\n\n') if p.strip()]
        summary = paragraphs[0] if paragraphs else ""

        return {
            'headings': headings[:10],  # 最多10个标题
            'summary': summary[:500],  # 最多500字符摘要
            'topics': self._extract_keywords(content),
            'document_type': self._classify_document_type(content)
        }

    def _extract_keywords(self, content: str, max_keywords: int = 10) -> List[str]:
        """提取关键词"""
        # 简单的关键词提取
        words = content.lower().split()
        # 移除常见停用词
        stop_words = {'的', '了', '是', '在', '有', '和', '与', '及', '或', 'the', 'and', 'or', 'of', 'to', 'in', 'for', 'with'}
        words = [word for word in words if word not in stop_words and len(word) > 2]

        # 统计词频
        word_freq = {}
        for word in words:
            word_freq[word] = word_freq.get(word, 0) + 1

        # 按频率排序并返回前N个
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        return [word for word, freq in sorted_words[:max_keywords]]

    def _classify_document_type(self, content: str) -> str:
        """分类文档类型"""
        content_lower = content.lower()

        # 简单的文档类型分类
        if '报告' in content or 'report' in content_lower:
            return 'report'
        elif '教程' in content or 'tutorial' in content_lower:
            return 'tutorial'
        elif '手册' in content or 'manual' in content_lower:
            return 'manual'
        elif '介绍' in content or 'introduction' in content_lower:
            return 'introduction'
        else:
            return 'general'

    def _get_default_validation_rules(self) -> Dict[str, Any]:
        """获取默认验证规则"""
        return {
            'min_section_length': 50,
            'max_section_length': 2000,
            'max_title_length': 100,
            'max_sections': 50,
            'min_sections': 1
        }

    def _calculate_structure_quality_score(
        self,
        statistics: Dict[str, Any],
        issues: List[Dict[str, Any]],
        warnings: List[Dict[str, Any]]
    ) -> float:
        """计算结构质量评分"""
        base_score = 1.0

        # 扣除问题分数
        base_score -= len(issues) * 0.2
        base_score -= len(warnings) * 0.1

        # 基于统计信息调整
        if statistics['empty_sections'] > 0:
            base_score -= statistics['empty_sections'] * 0.1

        if statistics['total_sections'] == 0:
            base_score = 0.0

        return max(0.0, min(1.0, base_score))