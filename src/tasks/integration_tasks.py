"""
最终整合任务

处理TTS音频生成和HTML演示文稿整合的异步任务。
"""

import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime
import json
import os
import base64
from pathlib import Path

from src.core.celery_app import celery_app, create_task_decorator
from src.config.settings import settings
from src.config.logging import worker_logger
from src.factories import TTSProviderFactory, TTSProviderRouter
from src.interfaces.tts_provider import VoiceConfig, AudioSettings, AudioFormat, VoiceGender, SpeechSpeed


@create_task_decorator(
    name='integration.generate_audio',
    queue='final_integration',
    soft_time_limit=settings.tts_generation_timeout,
    time_limit=settings.tts_generation_timeout + 60
)
def generate_audio_task(self, speaker_script: str, task_params: Dict[str, Any]) -> Dict[str, Any]:
    """
    生成音频旁白

    Args:
        speaker_script: 演讲者讲稿
        task_params: 任务参数

    Returns:
        Dict[str, Any]: 音频生成结果
    """
    task_id = self.request.id
    voice_language = task_params.get('voice_language', 'zh-CN')
    voice_gender = task_params.get('voice_gender', 'female')

    worker_logger.info(
        f"🎵 开始生成音频旁白",
        extra={
            "task_id": task_id,
            "script_length": len(speaker_script),
            "voice_language": voice_language,
            "voice_gender": voice_gender
        }
    )

    try:
        self.update_progress(10, 100, "初始化TTS提供商...")

        # 创建TTS路由器
        tts_router = TTSProviderRouter()

        # 加载可用语音
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            # 获取TTS提供商
            tts_factory = TTSProviderFactory()
            await tts_factory.load_all_voices()

            # 查找合适的语音
            voice_result = tts_factory.find_voice_by_criteria(
                language=voice_language,
                gender=voice_gender
            )

            if not voice_result:
                # 如果没找到指定语音，使用第一个可用的
                provider_name = tts_factory.get_best_available_provider()
                if provider_name:
                    provider = tts_factory.create_provider(provider_name)
                    voices = await provider.get_available_voices()
                    if voices:
                        voice_config = voices[0]
                        worker_logger.warning(
                            f"未找到指定语音，使用默认语音: {voice_config.name}",
                            extra={"task_id": task_id}
                        )
                    else:
                        raise Exception("没有可用的语音")
                else:
                    raise Exception("没有可用的TTS提供商")
            else:
                provider_name, voice_config = voice_result

            self.update_progress(20, 100, f"使用语音: {voice_config.name}")

            # 配置音频设置
            audio_settings = AudioSettings(
                format=AudioFormat.MP3,
                quality="high",
                speed=SpeechSpeed.NORMAL,
                pitch=1.0,
                volume=1.0,
                sample_rate=22050
            )

            # 分割长文本
            provider = tts_factory.create_provider(provider_name)
            text_chunks = provider.split_text_for_processing(speaker_script, max_length=4000)

            worker_logger.info(
                f"文本分割为 {len(text_chunks)} 个片段",
                extra={"task_id": task_id}
            )

            self.update_progress(30, 100, f"开始生成 {len(text_chunks)} 个音频片段...")

            # 生成音频片段
            audio_chunks = []
            total_cost = 0.0

            for i, chunk in enumerate(text_chunks):
                self.update_progress(
                    30 + (i / len(text_chunks)) * 50, 100,
                    f"生成音频片段 {i+1}/{len(text_chunks)}..."
                )

                # 生成单个音频片段
                audio_result = await provider.text_to_speech(
                    chunk,
                    voice_config,
                    audio_settings
                )

                audio_chunks.append(audio_result)
                total_cost += audio_result.cost

                worker_logger.info(
                    f"音频片段 {i+1} 生成完成，时长: {audio_result.duration:.2f}s",
                    extra={"task_id": task_id}
                )

            self.update_progress(80, 100, "合并音频片段...")

            # 合并音频片段
            if len(audio_chunks) > 1:
                final_audio = await provider.concatenate_audio(audio_chunks, AudioFormat.MP3)
            else:
                final_audio = audio_chunks[0]

            # 保存音频文件
            audio_filename = f"audio_{task_id}.mp3"
            audio_path = f"output/audio/{audio_filename}"
            os.makedirs(os.path.dirname(audio_path), exist_ok=True)

            final_audio.save_to_file(audio_path)

            # 转换为Base64编码（用于嵌入HTML）
            audio_base64 = base64.b64encode(final_audio.audio_data).decode('utf-8')

            self.update_progress(100, 100, f"音频生成完成，时长: {final_audio.duration:.2f}s")

            result = {
                'audio_filename': audio_filename,
                'audio_path': audio_path,
                'audio_base64': audio_base64,
                'duration_seconds': final_audio.duration,
                'file_size_bytes': final_audio.size,
                'sample_rate': final_audio.sample_rate,
                'format': final_audio.format.value,
                'total_cost': total_cost,
                'chunks_processed': len(text_chunks),
                'voice_used': {
                    'provider': provider_name,
                    'voice_id': voice_config.voice_id,
                    'voice_name': voice_config.name,
                    'language': voice_config.language
                },
                'generated_at': datetime.now().isoformat()
            }

            worker_logger.info(
                f"✅ 音频生成完成",
                extra={
                    "task_id": task_id,
                    "duration": final_audio.duration,
                    "cost": total_cost,
                    "provider": provider_name
                }
            )

            return result

        finally:
            loop.close()

    except Exception as e:
        worker_logger.error(
            f"❌ 音频生成失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise


@create_task_decorator(
    name='integration.create_html_presentation',
    queue='final_integration'
)
def create_html_presentation_task(
    self,
    slides_data: List[Dict[str, Any]],
    audio_data: Dict[str, Any],
    document_metadata: Dict[str, Any]
) -> Dict[str, Any]:
    """
    创建HTML演示文稿

    Args:
        slides_data: 幻灯片数据
        audio_data: 音频数据
        document_metadata: 文档元数据

    Returns:
        Dict[str, Any]: HTML创建结果
    """
    task_id = self.request.id

    worker_logger.info(
        f"🖼️ 开始创建HTML演示文稿",
        extra={
            "task_id": task_id,
            "slides_count": len(slides_data),
            "audio_duration": audio_data['duration_seconds']
        }
    )

    try:
        self.update_progress(10, 100, "准备HTML模板...")

        # 生成HTML内容
        html_content = self._generate_html_presentation(
            slides_data,
            audio_data,
            document_metadata
        )

        self.update_progress(50, 100, "生成CSS样式...")

        # 生成CSS样式
        css_content = self._generate_css_styles()

        self.update_progress(70, 100, "生成JavaScript代码...")

        # 生成JavaScript代码
        js_content = self._generate_javascript_code(len(slides_data))

        self.update_progress(90, 100, "整合最终HTML文件...")

        # 整合完整的HTML文件
        complete_html = self._create_complete_html(
            html_content,
            css_content,
            js_content,
            audio_data,
            document_metadata
        )

        # 保存HTML文件
        html_filename = f"presentation_{task_id}.html"
        html_path = f"output/presentations/{html_filename}"
        os.makedirs(os.path.dirname(html_path), exist_ok=True)

        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(complete_html)

        file_size = len(complete_html.encode('utf-8'))

        self.update_progress(100, 100, "HTML演示文稿创建完成")

        result = {
            'html_filename': html_filename,
            'html_path': html_path,
            'file_size_bytes': file_size,
            'slides_count': len(slides_data),
            'includes_audio': True,
            'audio_duration': audio_data['duration_seconds'],
            'created_at': datetime.now().isoformat()
        }

        worker_logger.info(
            f"✅ HTML演示文稿创建完成",
            extra={
                "task_id": task_id,
                "file_size": file_size,
                "filename": html_filename
            }
        )

        return result

    except Exception as e:
        worker_logger.error(
            f"❌ HTML演示文稿创建失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise

    def _generate_html_presentation(
        self,
        slides_data: List[Dict[str, Any]],
        audio_data: Dict[str, Any],
        document_metadata: Dict[str, Any]
    ) -> str:
        """生成演示文稿HTML内容"""
        slides_html = []

        for i, slide in enumerate(slides_data):
            slide_html = f"""
            <div class="slide" id="slide-{i}" data-slide="{i}" {'' if i == 0 else 'style="display: none;"'}>
                <div class="slide-header">
                    <h1 class="slide-title">{slide['title']}</h1>
                    <div class="slide-number">第 {slide['slide_number']} 页 / 共 {len(slides_data)} 页</div>
                </div>
                <div class="slide-content">
                    <ul class="bullet-points">
            """

            for point in slide['bullet_points']:
                slide_html += f"                        <li>{point}</li>\n"

            slide_html += """
                    </ul>
                </div>
                <div class="slide-notes">
                    <h3>演讲者备注</h3>
                    <p>{}</p>
                </div>
            </div>
            """.format(slide['speaker_notes'])

            slides_html.append(slide_html)

        return '\n'.join(slides_html)

    def _generate_css_styles(self) -> str:
        """生成CSS样式"""
        return """
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Microsoft YaHei', 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: #333;
            overflow: hidden;
            height: 100vh;
        }

        .presentation-container {
            width: 100vw;
            height: 100vh;
            display: flex;
            flex-direction: column;
        }

        .presentation-header {
            background: rgba(255, 255, 255, 0.95);
            padding: 1rem 2rem;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
            z-index: 100;
        }

        .presentation-title {
            font-size: 1.5rem;
            font-weight: 600;
            color: #2c3e50;
            margin-bottom: 0.5rem;
        }

        .presentation-meta {
            font-size: 0.9rem;
            color: #7f8c8d;
        }

        .slide-container {
            flex: 1;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 2rem;
        }

        .slide {
            background: white;
            border-radius: 15px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2);
            padding: 3rem;
            max-width: 900px;
            width: 100%;
            max-height: 70vh;
            overflow-y: auto;
            animation: slideIn 0.5s ease-out;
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

        .slide-header {
            border-bottom: 3px solid #3498db;
            padding-bottom: 1rem;
            margin-bottom: 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .slide-title {
            font-size: 2.2rem;
            font-weight: 700;
            color: #2c3e50;
            flex: 1;
        }

        .slide-number {
            font-size: 1rem;
            color: #7f8c8d;
            background: #ecf0f1;
            padding: 0.5rem 1rem;
            border-radius: 20px;
        }

        .slide-content {
            margin-bottom: 2rem;
        }

        .bullet-points {
            list-style: none;
            padding: 0;
        }

        .bullet-points li {
            font-size: 1.3rem;
            line-height: 1.8;
            margin-bottom: 1rem;
            padding-left: 2rem;
            position: relative;
        }

        .bullet-points li::before {
            content: '▶';
            position: absolute;
            left: 0;
            color: #3498db;
            font-size: 1rem;
        }

        .slide-notes {
            background: #f8f9fa;
            border-radius: 8px;
            padding: 1.5rem;
            border-left: 4px solid #e74c3c;
        }

        .slide-notes h3 {
            color: #e74c3c;
            font-size: 1.1rem;
            margin-bottom: 0.5rem;
        }

        .slide-notes p {
            color: #5d6d7e;
            line-height: 1.6;
        }

        .controls {
            background: rgba(255, 255, 255, 0.95);
            padding: 1rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            box-shadow: 0 -2px 10px rgba(0, 0, 0, 0.1);
        }

        .nav-buttons {
            display: flex;
            gap: 1rem;
        }

        .btn {
            background: #3498db;
            color: white;
            border: none;
            padding: 0.8rem 1.5rem;
            border-radius: 25px;
            cursor: pointer;
            font-size: 1rem;
            font-weight: 500;
            transition: all 0.3s ease;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        .btn:hover {
            background: #2980b9;
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(52, 152, 219, 0.3);
        }

        .btn:disabled {
            background: #bdc3c7;
            cursor: not-allowed;
            transform: none;
            box-shadow: none;
        }

        .audio-controls {
            display: flex;
            align-items: center;
            gap: 1rem;
        }

        .audio-player {
            display: flex;
            align-items: center;
            gap: 1rem;
        }

        .progress-bar {
            flex: 1;
            min-width: 200px;
            height: 6px;
            background: #ecf0f1;
            border-radius: 3px;
            overflow: hidden;
        }

        .progress-fill {
            height: 100%;
            background: #3498db;
            width: 0%;
            transition: width 0.1s ease;
        }

        .time-display {
            font-size: 0.9rem;
            color: #7f8c8d;
            min-width: 100px;
        }

        @media (max-width: 768px) {
            .slide {
                padding: 2rem;
                margin: 1rem;
            }

            .slide-title {
                font-size: 1.8rem;
            }

            .bullet-points li {
                font-size: 1.1rem;
            }

            .controls {
                flex-direction: column;
                gap: 1rem;
            }

            .audio-controls {
                width: 100%;
                justify-content: center;
            }
        }
        """

    def _generate_javascript_code(self, slides_count: int) -> str:
        """生成JavaScript代码"""
        return f"""
        class PresentationController {{
            constructor() {{
                this.currentSlide = 0;
                this.totalSlides = {slides_count};
                this.audio = null;
                this.isPlaying = false;
                this.init();
            }}

            init() {{
                this.setupEventListeners();
                this.setupAudio();
                this.updateUI();
            }}

            setupEventListeners() {{
                // 导航按钮
                document.getElementById('prevBtn').addEventListener('click', () => this.previousSlide());
                document.getElementById('nextBtn').addEventListener('click', () => this.nextSlide());

                // 音频控制
                document.getElementById('playBtn').addEventListener('click', () => this.toggleAudio());

                // 键盘导航
                document.addEventListener('keydown', (e) => {{
                    switch(e.key) {{
                        case 'ArrowLeft':
                        case 'ArrowUp':
                            this.previousSlide();
                            break;
                        case 'ArrowRight':
                        case 'ArrowDown':
                        case ' ':
                            this.nextSlide();
                            break;
                        case 'Home':
                            this.goToSlide(0);
                            break;
                        case 'End':
                            this.goToSlide(this.totalSlides - 1);
                            break;
                    }}
                }});

                // 触摸支持
                let startX = 0;
                document.addEventListener('touchstart', (e) => {{
                    startX = e.touches[0].clientX;
                }});

                document.addEventListener('touchend', (e) => {{
                    const endX = e.changedTouches[0].clientX;
                    const diff = startX - endX;

                    if (Math.abs(diff) > 50) {{
                        if (diff > 0) {{
                            this.nextSlide();
                        }} else {{
                            this.previousSlide();
                        }}
                    }}
                }});
            }}

            setupAudio() {{
                this.audio = document.getElementById('audioPlayer');
                if (this.audio) {{
                    this.audio.addEventListener('timeupdate', () => this.updateProgress());
                    this.audio.addEventListener('ended', () => this.audioEnded());
                    this.audio.addEventListener('loadedmetadata', () => this.updateTimeDisplay());
                }}
            }}

            goToSlide(index) {{
                if (index < 0 || index >= this.totalSlides) return;

                // 隐藏当前幻灯片
                document.getElementById(`slide-${{this.currentSlide}}`).style.display = 'none';

                // 显示新幻灯片
                this.currentSlide = index;
                document.getElementById(`slide-${{this.currentSlide}}`).style.display = 'block';

                this.updateUI();
            }}

            nextSlide() {{
                this.goToSlide(this.currentSlide + 1);
            }}

            previousSlide() {{
                this.goToSlide(this.currentSlide - 1);
            }}

            toggleAudio() {{
                if (!this.audio) return;

                if (this.isPlaying) {{
                    this.audio.pause();
                    this.isPlaying = false;
                    document.getElementById('playBtn').innerHTML = '▶️ 播放音频';
                }} else {{
                    this.audio.play();
                    this.isPlaying = true;
                    document.getElementById('playBtn').innerHTML = '⏸️ 暂停音频';
                }}
            }}

            updateProgress() {{
                if (!this.audio) return;

                const progress = (this.audio.currentTime / this.audio.duration) * 100;
                document.querySelector('.progress-fill').style.width = progress + '%';
                this.updateTimeDisplay();
            }}

            updateTimeDisplay() {{
                if (!this.audio) return;

                const current = this.formatTime(this.audio.currentTime);
                const total = this.formatTime(this.audio.duration);
                document.querySelector('.time-display').textContent = `${{current}} / ${{total}}`;
            }}

            formatTime(seconds) {{
                const mins = Math.floor(seconds / 60);
                const secs = Math.floor(seconds % 60);
                return `${{mins}}:${{secs.toString().padStart(2, '0')}}`;
            }}

            audioEnded() {{
                this.isPlaying = false;
                document.getElementById('playBtn').innerHTML = '▶️ 播放音频';
            }}

            updateUI() {{
                // 更新导航按钮状态
                document.getElementById('prevBtn').disabled = this.currentSlide === 0;
                document.getElementById('nextBtn').disabled = this.currentSlide === this.totalSlides - 1;

                // 更新进度指示器
                const progressText = `第 ${{this.currentSlide + 1}} 页 / 共 ${{this.totalSlides}} 页`;
                document.querySelector('.slide-progress').textContent = progressText;
            }}
        }}

        // 初始化
        document.addEventListener('DOMContentLoaded', () => {{
            new PresentationController();
        }});
        """

    def _create_complete_html(
        self,
        html_content: str,
        css_content: str,
        js_content: str,
        audio_data: Dict[str, Any],
        document_metadata: Dict[str, Any]
    ) -> str:
        """创建完整的HTML文件"""
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PPT-Agent 生成的演示文稿 - {document_metadata.get('filename', '未命名')}</title>
    <style>
{css_content}
    </style>
</head>
<body>
    <div class="presentation-container">
        <header class="presentation-header">
            <h1 class="presentation-title">PPT-Agent 生成的演示文稿</h1>
            <div class="presentation-meta">
                原文档: {document_metadata.get('filename', '未命名')} |
                生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')} |
                幻灯片数: {document_metadata.get('total_sections', 0)} |
                音频时长: {audio_data['duration_seconds']:.1f}秒
            </div>
        </header>

        <main class="slide-container">
{html_content}
        </main>

        <footer class="controls">
            <div class="nav-buttons">
                <button id="prevBtn" class="btn">⬅️ 上一页</button>
                <button id="nextBtn" class="btn">下一页 ➡️</button>
            </div>

            <div class="audio-controls">
                <button id="playBtn" class="btn">▶️ 播放音频</button>
                <div class="audio-player">
                    <div class="progress-bar">
                        <div class="progress-fill"></div>
                    </div>
                    <div class="time-display">0:00 / 0:00</div>
                </div>
            </div>

            <div class="slide-progress">第 1 页 / 共 {document_metadata.get('total_sections', 0)} 页</div>
        </footer>
    </div>

    <audio id="audioPlayer" preload="metadata">
        <source src="data:audio/mp3;base64,{audio_data['audio_base64']}" type="audio/mpeg">
        您的浏览器不支持音频播放。
    </audio>

    <script>
{js_content}
    </script>
</body>
</html>"""


@create_task_decorator(
    name='integration.final_workflow',
    queue='final_integration'
)
def start_final_integration_workflow(self, generation_result: Dict[str, Any]) -> Dict[str, Any]:
    """
    启动最终整合工作流

    Args:
        generation_result: 内容生成结果

    Returns:
        Dict[str, Any]: 最终结果
    """
    task_id = self.request.id
    slides_data = generation_result['slides']
    speaker_script = generation_result['speaker_script']
    document_data = generation_result['document_data']

    worker_logger.info(
        f"🎬 启动最终整合工作流",
        extra={
            "task_id": task_id,
            "slides_count": len(slides_data)
        }
    )

    try:
        self.update_progress(10, 100, "开始生成音频旁白...")

        # 生成音频
        audio_result = generate_audio_task.apply_async(
            args=[speaker_script, document_data.get('task_params', {})]
        ).get()

        self.update_progress(60, 100, "音频生成完成，开始创建HTML演示文稿...")

        # 创建HTML演示文稿
        html_result = create_html_presentation_task.apply_async(
            args=[slides_data, audio_result, document_data['metadata']]
        ).get()

        self.update_progress(90, 100, "计算最终统计信息...")

        # 计算最终统计信息
        total_cost = (
            sum(slide.get('cost', 0) for slide in slides_data) +
            audio_result['total_cost']
        )

        processing_time = (
            datetime.now() -
            datetime.fromisoformat(document_data['metadata']['processed_at'])
        ).total_seconds()

        # 准备最终结果
        final_result = {
            'status': 'SUCCESS',
            'presentation_file': html_result['html_filename'],
            'presentation_path': html_result['html_path'],
            'file_size_bytes': html_result['file_size_bytes'],
            'slides_count': len(slides_data),
            'audio_duration_seconds': audio_result['duration_seconds'],
            'processing_time_seconds': processing_time,
            'total_cost_usd': total_cost,
            'quality_metrics': generation_result['statistics'],
            'audio_info': {
                'provider': audio_result['voice_used']['provider'],
                'voice_name': audio_result['voice_used']['voice_name'],
                'language': audio_result['voice_used']['language'],
                'format': audio_result['format']
            },
            'document_info': {
                'filename': document_data['filename'],
                'total_words': document_data['metadata']['total_words'],
                'total_chars': document_data['metadata']['total_chars']
            },
            'completed_at': datetime.now().isoformat()
        }

        # 保存最终结果
        result_path = f"output/results/final_result_{task_id}.json"
        os.makedirs(os.path.dirname(result_path), exist_ok=True)

        with open(result_path, 'w', encoding='utf-8') as f:
            json.dump(final_result, f, ensure_ascii=False, indent=2)

        self.update_progress(100, 100, "演示文稿生成完成！")

        worker_logger.info(
            f"🎉 演示文稿生成完成",
            extra={
                "task_id": task_id,
                "filename": html_result['html_filename'],
                "processing_time": processing_time,
                "total_cost": total_cost
            }
        )

        return final_result

    except Exception as e:
        worker_logger.error(
            f"❌ 最终整合工作流失败",
            extra={
                "task_id": task_id,
                "error": str(e)
            }
        )
        raise