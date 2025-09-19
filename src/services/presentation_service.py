"""
演示文稿集成服务

提供HTML演示文稿生成、资源整合和最终输出相关的业务逻辑。
"""

import os
import json
import base64
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path
import tempfile

from src.config.logging import worker_logger


class PresentationService:
    """演示文稿集成服务类"""

    def __init__(self):
        self.template_dir = Path(__file__).parent.parent / "templates"
        self.static_dir = Path(__file__).parent.parent / "static"

    async def generate_html_presentation(
        self,
        slides: List[Dict[str, Any]],
        audio_info: Dict[str, Any] = None,
        presentation_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        生成HTML演示文稿

        Args:
            slides: 幻灯片数据列表
            audio_info: 音频信息
            presentation_options: 演示文稿选项

        Returns:
            Dict[str, Any]: 生成结果
        """
        presentation_options = presentation_options or {}

        try:
            worker_logger.info(
                f"开始生成HTML演示文稿，幻灯片数量: {len(slides)}",
                extra={"slides_count": len(slides)}
            )

            # 准备演示文稿数据
            presentation_data = self._prepare_presentation_data(
                slides, audio_info, presentation_options
            )

            # 生成HTML内容
            html_content = await self._generate_html_content(
                presentation_data, presentation_options
            )

            # 处理资源文件
            resources = await self._process_resources(
                audio_info, presentation_options
            )

            # 创建输出目录和文件
            output_info = await self._create_output_files(
                html_content, resources, presentation_options
            )

            result = {
                'presentation_info': {
                    'title': presentation_data['title'],
                    'slide_count': len(slides),
                    'has_audio': audio_info is not None,
                    'total_duration': audio_info.get('synthesis_summary', {}).get('total_duration_seconds', 0) if audio_info else 0,
                    'generated_at': datetime.now().isoformat()
                },
                'output_files': output_info,
                'presentation_data': presentation_data,
                'generation_options': presentation_options
            }

            worker_logger.info(
                f"HTML演示文稿生成完成",
                extra={
                    "output_file": output_info.get('html_file'),
                    "slide_count": len(slides),
                    "has_audio": audio_info is not None
                }
            )

            return result

        except Exception as e:
            worker_logger.error(f"HTML演示文稿生成失败: {e}")
            raise

    async def generate_presenter_notes(
        self,
        slides: List[Dict[str, Any]],
        speaker_script: str = None,
        notes_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        生成演讲者备注

        Args:
            slides: 幻灯片数据列表
            speaker_script: 演讲者讲稿
            notes_options: 备注选项

        Returns:
            Dict[str, Any]: 备注内容
        """
        notes_options = notes_options or {}

        try:
            # 提取每张幻灯片的备注
            slide_notes = []
            for i, slide in enumerate(slides):
                notes = {
                    'slide_number': i + 1,
                    'slide_title': slide.get('title', ''),
                    'bullet_points': slide.get('bullet_points', []),
                    'speaker_notes': slide.get('speaker_notes', ''),
                    'estimated_duration': self._estimate_slide_duration(slide)
                }
                slide_notes.append(notes)

            # 生成整体备注文档
            notes_content = self._generate_notes_content(
                slide_notes, speaker_script, notes_options
            )

            # 生成不同格式的输出
            output_formats = notes_options.get('formats', ['html', 'text'])
            output_files = {}

            for format_type in output_formats:
                if format_type == 'html':
                    output_files['html'] = self._generate_html_notes(notes_content)
                elif format_type == 'text':
                    output_files['text'] = self._generate_text_notes(notes_content)
                elif format_type == 'json':
                    output_files['json'] = self._generate_json_notes(notes_content)

            return {
                'notes_content': notes_content,
                'slide_notes': slide_notes,
                'output_files': output_files,
                'generated_at': datetime.now().isoformat()
            }

        except Exception as e:
            worker_logger.error(f"演讲者备注生成失败: {e}")
            raise

    async def export_presentation(
        self,
        presentation_data: Dict[str, Any],
        export_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        导出演示文稿

        Args:
            presentation_data: 演示文稿数据
            export_options: 导出选项

        Returns:
            Dict[str, Any]: 导出结果
        """
        export_options = export_options or {}

        try:
            export_formats = export_options.get('formats', ['html'])
            export_files = {}

            for format_type in export_formats:
                if format_type == 'html':
                    export_files['html'] = await self._export_html_package(
                        presentation_data, export_options
                    )
                elif format_type == 'json':
                    export_files['json'] = await self._export_json_data(
                        presentation_data, export_options
                    )
                elif format_type == 'pdf':
                    export_files['pdf'] = await self._export_pdf(
                        presentation_data, export_options
                    )

            return {
                'export_files': export_files,
                'export_summary': {
                    'formats': list(export_files.keys()),
                    'total_files': len(export_files),
                    'exported_at': datetime.now().isoformat()
                }
            }

        except Exception as e:
            worker_logger.error(f"演示文稿导出失败: {e}")
            raise

    def _prepare_presentation_data(
        self,
        slides: List[Dict[str, Any]],
        audio_info: Dict[str, Any],
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """准备演示文稿数据"""
        # 基础演示文稿信息
        presentation_data = {
            'title': options.get('title', '演示文稿'),
            'subtitle': options.get('subtitle', ''),
            'author': options.get('author', ''),
            'date': datetime.now().strftime('%Y年%m月%d日'),
            'slides': slides,
            'slide_count': len(slides),
            'theme': options.get('theme', 'default'),
            'has_audio': audio_info is not None
        }

        # 添加音频信息
        if audio_info:
            presentation_data['audio'] = {
                'combined_audio_file': audio_info.get('combined_audio', {}).get('file_path'),
                'total_duration': audio_info.get('synthesis_summary', {}).get('total_duration_seconds', 0),
                'timeline': audio_info.get('timeline', [])
            }

        # 添加导航信息
        presentation_data['navigation'] = self._generate_navigation_data(slides)

        return presentation_data

    def _generate_navigation_data(self, slides: List[Dict[str, Any]]) -> Dict[str, Any]:
        """生成导航数据"""
        navigation = {
            'sections': [],
            'slide_titles': []
        }

        current_section = None
        section_slides = []

        for i, slide in enumerate(slides):
            title = slide.get('title', f'幻灯片 {i+1}')
            navigation['slide_titles'].append({
                'index': i,
                'title': title,
                'short_title': title[:30] + '...' if len(title) > 30 else title
            })

            # 根据标题层级检测章节
            if self._is_section_title(title):
                if current_section and section_slides:
                    navigation['sections'].append({
                        'title': current_section,
                        'start_slide': section_slides[0],
                        'end_slide': section_slides[-1],
                        'slide_count': len(section_slides)
                    })

                current_section = title
                section_slides = [i]
            else:
                if current_section:
                    section_slides.append(i)

        # 添加最后一个章节
        if current_section and section_slides:
            navigation['sections'].append({
                'title': current_section,
                'start_slide': section_slides[0],
                'end_slide': section_slides[-1],
                'slide_count': len(section_slides)
            })

        return navigation

    async def _generate_html_content(
        self,
        presentation_data: Dict[str, Any],
        options: Dict[str, Any]
    ) -> str:
        """生成HTML内容"""
        # 选择模板
        template_name = options.get('template', 'default')
        template_path = self.template_dir / f"{template_name}.html"

        # 如果模板不存在，使用默认模板
        if not template_path.exists():
            template_content = self._get_default_template()
        else:
            with open(template_path, 'r', encoding='utf-8') as f:
                template_content = f.read()

        # 替换模板变量
        html_content = self._render_template(template_content, presentation_data, options)

        return html_content

    def _get_default_template(self) -> str:
        """获取默认HTML模板"""
        return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{title}}</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: #333;
            overflow: hidden;
        }

        .presentation-container {
            position: relative;
            width: 100vw;
            height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .slide {
            background: white;
            border-radius: 12px;
            padding: 60px;
            max-width: 900px;
            width: 90%;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            display: none;
            animation: slideIn 0.5s ease-out;
        }

        .slide.active {
            display: block;
        }

        @keyframes slideIn {
            from {
                opacity: 0;
                transform: translateY(30px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .slide h1 {
            font-size: 2.5em;
            margin-bottom: 40px;
            color: #2c3e50;
            text-align: center;
            border-bottom: 3px solid #3498db;
            padding-bottom: 20px;
        }

        .slide h2 {
            font-size: 2em;
            margin-bottom: 30px;
            color: #34495e;
        }

        .slide ul {
            list-style: none;
            margin-left: 0;
        }

        .slide li {
            font-size: 1.3em;
            line-height: 1.8;
            margin-bottom: 15px;
            padding-left: 30px;
            position: relative;
        }

        .slide li:before {
            content: "▶";
            color: #3498db;
            position: absolute;
            left: 0;
            top: 0;
        }

        .controls {
            position: fixed;
            bottom: 30px;
            left: 50%;
            transform: translateX(-50%);
            display: flex;
            gap: 15px;
            z-index: 1000;
        }

        .control-btn {
            background: rgba(255,255,255,0.9);
            border: none;
            border-radius: 50px;
            padding: 15px 25px;
            font-size: 16px;
            cursor: pointer;
            transition: all 0.3s ease;
            backdrop-filter: blur(10px);
        }

        .control-btn:hover {
            background: white;
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.2);
        }

        .progress-bar {
            position: fixed;
            bottom: 0;
            left: 0;
            height: 4px;
            background: #3498db;
            transition: width 0.3s ease;
            z-index: 1000;
        }

        .slide-counter {
            position: fixed;
            top: 30px;
            right: 30px;
            background: rgba(255,255,255,0.9);
            padding: 10px 20px;
            border-radius: 25px;
            font-weight: bold;
            backdrop-filter: blur(10px);
        }

        .audio-controls {
            position: fixed;
            top: 30px;
            left: 30px;
            background: rgba(255,255,255,0.9);
            padding: 15px;
            border-radius: 12px;
            backdrop-filter: blur(10px);
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .audio-btn {
            background: #3498db;
            color: white;
            border: none;
            border-radius: 8px;
            padding: 8px 12px;
            cursor: pointer;
            font-size: 14px;
        }

        .audio-btn:hover {
            background: #2980b9;
        }
    </style>
</head>
<body>
    <div class="presentation-container">
        {{slides_content}}
    </div>

    <div class="slide-counter">
        <span id="current-slide">1</span> / <span id="total-slides">{{slide_count}}</span>
    </div>

    {{audio_controls}}

    <div class="controls">
        <button class="control-btn" onclick="previousSlide()">◀ 上一张</button>
        <button class="control-btn" onclick="togglePresentation()">⏸ 暂停</button>
        <button class="control-btn" onclick="nextSlide()">下一张 ▶</button>
    </div>

    <div class="progress-bar" id="progress-bar"></div>

    {{audio_element}}

    <script>
        let currentSlide = 0;
        const totalSlides = {{slide_count}};
        const slides = document.querySelectorAll('.slide');
        let isPaused = false;
        {{audio_timeline}}

        function showSlide(index) {
            slides.forEach((slide, i) => {
                slide.classList.toggle('active', i === index);
            });

            document.getElementById('current-slide').textContent = index + 1;
            updateProgressBar();

            // 同步音频
            if (audioTimeline && audio) {
                const slideTime = audioTimeline[index];
                if (slideTime) {
                    audio.currentTime = slideTime.start_time;
                }
            }
        }

        function nextSlide() {
            if (currentSlide < totalSlides - 1) {
                currentSlide++;
                showSlide(currentSlide);
            }
        }

        function previousSlide() {
            if (currentSlide > 0) {
                currentSlide--;
                showSlide(currentSlide);
            }
        }

        function togglePresentation() {
            isPaused = !isPaused;
            const btn = document.querySelector('.control-btn:nth-child(2)');
            btn.textContent = isPaused ? '▶ 播放' : '⏸ 暂停';

            if (audio) {
                if (isPaused) {
                    audio.pause();
                } else {
                    audio.play();
                }
            }
        }

        function updateProgressBar() {
            const progress = ((currentSlide + 1) / totalSlides) * 100;
            document.getElementById('progress-bar').style.width = progress + '%';
        }

        // 键盘控制
        document.addEventListener('keydown', function(e) {
            switch(e.key) {
                case 'ArrowRight':
                case ' ':
                    e.preventDefault();
                    nextSlide();
                    break;
                case 'ArrowLeft':
                    e.preventDefault();
                    previousSlide();
                    break;
                case 'Escape':
                    togglePresentation();
                    break;
            }
        });

        // 音频同步
        {{audio_sync_script}}

        // 初始化
        showSlide(0);
    </script>
</body>
</html>'''

    def _render_template(
        self,
        template: str,
        data: Dict[str, Any],
        options: Dict[str, Any]
    ) -> str:
        """渲染模板"""
        # 生成幻灯片内容
        slides_html = ""
        for i, slide in enumerate(data['slides']):
            slide_html = f'''
            <div class="slide{' active' if i == 0 else ''}">
                <h2>{slide.get('title', f'幻灯片 {i+1}')}</h2>
                <ul>
            '''

            for bullet in slide.get('bullet_points', []):
                slide_html += f"<li>{bullet}</li>"

            slide_html += "</ul></div>"
            slides_html += slide_html

        # 生成音频控制
        audio_controls = ""
        audio_element = ""
        audio_timeline = "const audioTimeline = null; const audio = null;"
        audio_sync_script = ""

        if data.get('has_audio') and data.get('audio', {}).get('combined_audio_file'):
            audio_file = data['audio']['combined_audio_file']
            timeline = data['audio'].get('timeline', [])

            # 将音频文件转换为base64（简化版本，实际项目可能需要外部文件）
            audio_element = f'<audio id="audio" preload="auto"><source src="{audio_file}" type="audio/mpeg"></audio>'

            audio_controls = '''
            <div class="audio-controls">
                <button class="audio-btn" onclick="toggleAudio()">🔊 音频</button>
                <button class="audio-btn" onclick="restartAudio()">⏮ 重开始</button>
            </div>
            '''

            # 生成时间轴JavaScript
            timeline_js = json.dumps(timeline)
            audio_timeline = f"const audioTimeline = {timeline_js}; const audio = document.getElementById('audio');"

            audio_sync_script = '''
            function toggleAudio() {
                if (audio.paused) {
                    audio.play();
                } else {
                    audio.pause();
                }
            }

            function restartAudio() {
                audio.currentTime = 0;
                audio.play();
            }

            // 音频进度同步幻灯片
            if (audio) {
                audio.addEventListener('timeupdate', function() {
                    if (audioTimeline) {
                        for (let i = 0; i < audioTimeline.length; i++) {
                            const slide_time = audioTimeline[i];
                            if (audio.currentTime >= slide_time.start_time &&
                                audio.currentTime < slide_time.end_time &&
                                currentSlide !== slide_time.slide_index) {
                                currentSlide = slide_time.slide_index;
                                showSlide(currentSlide);
                                break;
                            }
                        }
                    }
                });
            }
            '''

        # 替换模板变量
        html_content = template
        replacements = {
            '{{title}}': data.get('title', '演示文稿'),
            '{{slide_count}}': str(data['slide_count']),
            '{{slides_content}}': slides_html,
            '{{audio_controls}}': audio_controls,
            '{{audio_element}}': audio_element,
            '{{audio_timeline}}': audio_timeline,
            '{{audio_sync_script}}': audio_sync_script
        }

        for placeholder, value in replacements.items():
            html_content = html_content.replace(placeholder, value)

        return html_content

    async def _process_resources(
        self,
        audio_info: Dict[str, Any],
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """处理资源文件"""
        resources = {
            'audio_files': [],
            'css_files': [],
            'js_files': [],
            'images': []
        }

        # 处理音频文件
        if audio_info and audio_info.get('combined_audio', {}).get('file_path'):
            audio_file = audio_info['combined_audio']['file_path']
            if os.path.exists(audio_file):
                resources['audio_files'].append({
                    'path': audio_file,
                    'type': 'audio/mpeg',
                    'size': os.path.getsize(audio_file)
                })

        return resources

    async def _create_output_files(
        self,
        html_content: str,
        resources: Dict[str, Any],
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """创建输出文件"""
        # 创建临时目录
        output_dir = tempfile.mkdtemp(prefix='presentation_')
        output_path = Path(output_dir)

        # 保存HTML文件
        html_file = output_path / "presentation.html"
        with open(html_file, 'w', encoding='utf-8') as f:
            f.write(html_content)

        # 复制资源文件
        resources_dir = output_path / "resources"
        resources_dir.mkdir(exist_ok=True)

        copied_files = []
        for audio_file_info in resources.get('audio_files', []):
            src_path = Path(audio_file_info['path'])
            dst_path = resources_dir / src_path.name

            import shutil
            shutil.copy2(src_path, dst_path)
            copied_files.append(str(dst_path))

        return {
            'output_directory': str(output_path),
            'html_file': str(html_file),
            'resources_directory': str(resources_dir),
            'resource_files': copied_files,
            'total_size': self._calculate_directory_size(output_path)
        }

    async def _export_html_package(
        self,
        presentation_data: Dict[str, Any],
        options: Dict[str, Any]
    ) -> str:
        """导出HTML包"""
        # 创建ZIP包
        import zipfile
        import tempfile

        zip_file = tempfile.NamedTemporaryFile(suffix='.zip', delete=False)

        with zipfile.ZipFile(zip_file.name, 'w', zipfile.ZIP_DEFLATED) as zipf:
            # 添加HTML文件
            output_files = presentation_data.get('output_files', {})
            if output_files.get('html_file'):
                zipf.write(output_files['html_file'], 'presentation.html')

            # 添加资源文件
            for resource_file in output_files.get('resource_files', []):
                filename = Path(resource_file).name
                zipf.write(resource_file, f'resources/{filename}')

        return zip_file.name

    async def _export_json_data(
        self,
        presentation_data: Dict[str, Any],
        options: Dict[str, Any]
    ) -> str:
        """导出JSON数据"""
        import tempfile

        # 清理数据（移除不可序列化的内容）
        export_data = {
            'presentation_info': presentation_data.get('presentation_info', {}),
            'slides': presentation_data.get('slides', []),
            'navigation': presentation_data.get('navigation', {}),
            'exported_at': datetime.now().isoformat()
        }

        json_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8')
        json.dump(export_data, json_file, ensure_ascii=False, indent=2)
        json_file.close()

        return json_file.name

    async def _export_pdf(
        self,
        presentation_data: Dict[str, Any],
        options: Dict[str, Any]
    ) -> str:
        """导出PDF（占位符实现）"""
        # 实际项目中可能需要使用工具如wkhtmltopdf或headless chrome
        worker_logger.warning("PDF导出功能尚未实现")
        return ""

    def _estimate_slide_duration(self, slide: Dict[str, Any]) -> float:
        """估算幻灯片时长"""
        # 基于内容长度估算
        bullet_count = len(slide.get('bullet_points', []))
        speaker_notes_length = len(slide.get('speaker_notes', ''))

        # 基础时间：每个要点15秒，演讲备注每100字30秒
        base_time = bullet_count * 15
        notes_time = (speaker_notes_length / 100) * 30

        return max(30, base_time + notes_time)  # 最少30秒

    def _is_section_title(self, title: str) -> bool:
        """判断是否为章节标题"""
        # 简单的章节检测逻辑
        section_keywords = ['第', '章', '部分', 'Chapter', 'Section', 'Part']
        return any(keyword in title for keyword in section_keywords)

    def _generate_notes_content(
        self,
        slide_notes: List[Dict[str, Any]],
        speaker_script: str,
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """生成备注内容"""
        total_duration = sum(note['estimated_duration'] for note in slide_notes)

        return {
            'slide_notes': slide_notes,
            'speaker_script': speaker_script or '',
            'summary': {
                'total_slides': len(slide_notes),
                'total_duration_minutes': round(total_duration / 60, 1),
                'average_slide_duration': round(total_duration / len(slide_notes), 1) if slide_notes else 0
            },
            'generated_at': datetime.now().isoformat()
        }

    def _generate_html_notes(self, notes_content: Dict[str, Any]) -> str:
        """生成HTML格式备注"""
        html = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>演讲者备注</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; line-height: 1.6; }}
        h1, h2 {{ color: #2c3e50; }}
        .slide-note {{ margin-bottom: 30px; padding: 20px; border-left: 4px solid #3498db; background: #f8f9fa; }}
        .duration {{ color: #7f8c8d; font-size: 0.9em; }}
    </style>
</head>
<body>
    <h1>演讲者备注</h1>
    <p>总时长: {notes_content['summary']['total_duration_minutes']} 分钟</p>
    <p>幻灯片数量: {notes_content['summary']['total_slides']}</p>
        """

        for note in notes_content['slide_notes']:
            html += f"""
    <div class="slide-note">
        <h2>幻灯片 {note['slide_number']}: {note['slide_title']}</h2>
        <p class="duration">预计时长: {note['estimated_duration']:.0f} 秒</p>
        <h3>要点:</h3>
        <ul>
            {''.join(f'<li>{point}</li>' for point in note['bullet_points'])}
        </ul>
        <h3>演讲备注:</h3>
        <p>{note['speaker_notes']}</p>
    </div>
            """

        if notes_content['speaker_script']:
            html += f"""
    <h2>完整演讲稿</h2>
    <div style="white-space: pre-wrap; background: #f8f9fa; padding: 20px; border-radius: 8px;">
{notes_content['speaker_script']}
    </div>
            """

        html += "</body></html>"
        return html

    def _generate_text_notes(self, notes_content: Dict[str, Any]) -> str:
        """生成文本格式备注"""
        text = f"演讲者备注\n{'='*50}\n\n"
        text += f"总时长: {notes_content['summary']['total_duration_minutes']} 分钟\n"
        text += f"幻灯片数量: {notes_content['summary']['total_slides']}\n\n"

        for note in notes_content['slide_notes']:
            text += f"幻灯片 {note['slide_number']}: {note['slide_title']}\n"
            text += f"预计时长: {note['estimated_duration']:.0f} 秒\n"
            text += "要点:\n"
            for point in note['bullet_points']:
                text += f"  • {point}\n"
            text += f"演讲备注:\n{note['speaker_notes']}\n\n"

        if notes_content['speaker_script']:
            text += f"完整演讲稿\n{'-'*30}\n{notes_content['speaker_script']}\n"

        return text

    def _generate_json_notes(self, notes_content: Dict[str, Any]) -> str:
        """生成JSON格式备注"""
        return json.dumps(notes_content, ensure_ascii=False, indent=2)

    def _calculate_directory_size(self, directory: Path) -> int:
        """计算目录大小"""
        total_size = 0
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                total_size += file_path.stat().st_size
        return total_size