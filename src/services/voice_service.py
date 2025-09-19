"""
语音合成服务

提供语音合成、音频处理和优化相关的业务逻辑。
"""

import asyncio
import os
import tempfile
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime
from pathlib import Path

from src.interfaces.tts_provider import VoiceConfig, AudioSettings, AudioResult
from src.factories.tts_factory import TTSProviderRouter
from src.config.logging import worker_logger
from src.config.settings import settings


class VoiceService:
    """语音合成服务类"""

    def __init__(self):
        self.tts_router = TTSProviderRouter()
        self.default_audio_settings = AudioSettings(
            format='mp3',
            sample_rate=24000,
            speed=1.0,
            volume=1.0
        )

    async def synthesize_presentation_audio(
        self,
        slides: List[Dict[str, Any]],
        voice_options: Dict[str, Any] = None,
        audio_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        为整个演示文稿合成音频

        Args:
            slides: 幻灯片列表
            voice_options: 语音选项
            audio_options: 音频选项

        Returns:
            Dict[str, Any]: 合成结果
        """
        voice_options = voice_options or {}
        audio_options = audio_options or {}

        try:
            worker_logger.info(
                f"开始合成演示文稿音频，幻灯片数量: {len(slides)}",
                extra={"slides_count": len(slides)}
            )

            # 选择合适的声音配置
            voice_config = await self._select_voice_config(voice_options)

            # 配置音频设置
            audio_settings = self._configure_audio_settings(audio_options)

            # 准备文本内容
            audio_segments = self._prepare_audio_segments(slides, voice_options)

            # 并行合成所有音频段
            synthesis_tasks = []
            for i, segment in enumerate(audio_segments):
                task = self._synthesize_single_segment(
                    segment, voice_config, audio_settings, i
                )
                synthesis_tasks.append(task)

            # 执行并行合成
            segment_results = await asyncio.gather(*synthesis_tasks, return_exceptions=True)

            # 处理合成结果
            successful_segments = []
            failed_segments = []
            total_cost = 0.0
            total_duration = 0.0

            for i, result in enumerate(segment_results):
                if isinstance(result, Exception):
                    failed_segments.append({
                        'segment_index': i,
                        'segment_title': audio_segments[i].get('title', ''),
                        'error': str(result)
                    })
                    worker_logger.error(
                        f"音频合成失败: 段落 {i+1}",
                        extra={"segment_title": audio_segments[i].get('title', ''), "error": str(result)}
                    )
                else:
                    successful_segments.append(result)
                    total_cost += result.provider_cost
                    total_duration += result.duration_seconds

            if not successful_segments:
                raise Exception("所有音频段合成失败")

            # 合并音频文件
            combined_audio = await self._combine_audio_segments(
                successful_segments, audio_settings, audio_options
            )

            # 生成时间轴
            timeline = self._generate_audio_timeline(successful_segments, audio_segments)

            result = {
                'combined_audio': {
                    'file_path': combined_audio.audio_file_path,
                    'duration_seconds': combined_audio.duration_seconds,
                    'file_size_bytes': combined_audio.file_size_bytes,
                    'format': combined_audio.format,
                    'sample_rate': combined_audio.sample_rate
                },
                'individual_segments': [self._audio_result_to_dict(segment) for segment in successful_segments],
                'failed_segments': failed_segments,
                'timeline': timeline,
                'synthesis_summary': {
                    'total_segments': len(audio_segments),
                    'successful_segments': len(successful_segments),
                    'failed_segments': len(failed_segments),
                    'total_duration_seconds': combined_audio.duration_seconds,
                    'total_cost_usd': round(total_cost, 4),
                    'voice_used': voice_config.voice_id,
                    'synthesized_at': datetime.now().isoformat()
                },
                'voice_config': self._voice_config_to_dict(voice_config),
                'audio_settings': self._audio_settings_to_dict(audio_settings)
            }

            worker_logger.info(
                f"演示文稿音频合成完成: {len(successful_segments)}/{len(audio_segments)} 成功",
                extra={
                    "successful_count": len(successful_segments),
                    "total_count": len(audio_segments),
                    "total_duration": combined_audio.duration_seconds,
                    "total_cost": total_cost
                }
            )

            return result

        except Exception as e:
            worker_logger.error(f"演示文稿音频合成失败: {e}")
            raise

    async def synthesize_speaker_script(
        self,
        speaker_script: str,
        voice_options: Dict[str, Any] = None,
        audio_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        合成演讲者讲稿音频

        Args:
            speaker_script: 演讲者讲稿
            voice_options: 语音选项
            audio_options: 音频选项

        Returns:
            Dict[str, Any]: 合成结果
        """
        voice_options = voice_options or {}
        audio_options = audio_options or {}

        try:
            worker_logger.info(
                f"开始合成演讲者讲稿音频，文本长度: {len(speaker_script)}",
                extra={"script_length": len(speaker_script)}
            )

            # 选择声音配置
            voice_config = await self._select_voice_config(voice_options)

            # 配置音频设置
            audio_settings = self._configure_audio_settings(audio_options)

            # 分段处理长文本
            text_segments = self._split_long_text(speaker_script, max_length=3000)

            # 并行合成所有段落
            synthesis_tasks = []
            for i, segment in enumerate(text_segments):
                task = self.tts_router.execute_with_fallback(
                    'synthesize_speech',
                    segment,
                    voice_config,
                    audio_settings
                )
                synthesis_tasks.append(task)

            segment_results = await asyncio.gather(*synthesis_tasks, return_exceptions=True)

            # 处理结果
            successful_segments = []
            failed_segments = []
            total_cost = 0.0

            for i, result in enumerate(segment_results):
                if isinstance(result, Exception):
                    failed_segments.append({
                        'segment_index': i,
                        'text_preview': text_segments[i][:100] + "...",
                        'error': str(result)
                    })
                else:
                    successful_segments.append(result)
                    total_cost += result.provider_cost

            if not successful_segments:
                raise Exception("所有文本段合成失败")

            # 合并音频
            combined_audio = await self._combine_audio_segments(
                successful_segments, audio_settings, audio_options
            )

            result = {
                'audio_result': self._audio_result_to_dict(combined_audio),
                'segment_count': len(text_segments),
                'successful_segments': len(successful_segments),
                'failed_segments': len(failed_segments),
                'total_cost_usd': round(total_cost, 4),
                'voice_config': self._voice_config_to_dict(voice_config),
                'audio_settings': self._audio_settings_to_dict(audio_settings),
                'synthesized_at': datetime.now().isoformat()
            }

            worker_logger.info(
                f"演讲者讲稿音频合成完成",
                extra={
                    "duration": combined_audio.duration_seconds,
                    "cost": total_cost
                }
            )

            return result

        except Exception as e:
            worker_logger.error(f"演讲者讲稿音频合成失败: {e}")
            raise

    async def optimize_audio_quality(
        self,
        audio_file_path: str,
        optimization_options: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        优化音频质量

        Args:
            audio_file_path: 音频文件路径
            optimization_options: 优化选项

        Returns:
            Dict[str, Any]: 优化结果
        """
        optimization_options = optimization_options or {}

        try:
            # 分析音频质量
            audio_analysis = await self._analyze_audio_quality(audio_file_path)

            # 根据分析结果决定是否需要优化
            if audio_analysis['quality_score'] >= optimization_options.get('quality_threshold', 0.8):
                return {
                    'optimized_audio_path': audio_file_path,
                    'optimization_applied': False,
                    'quality_analysis': audio_analysis,
                    'message': '音频质量已达标，无需优化'
                }

            # 应用音频优化
            optimized_path = await self._apply_audio_optimization(
                audio_file_path, optimization_options
            )

            # 重新分析优化后的质量
            optimized_analysis = await self._analyze_audio_quality(optimized_path)

            return {
                'optimized_audio_path': optimized_path,
                'optimization_applied': True,
                'quality_improvement': {
                    'before': audio_analysis,
                    'after': optimized_analysis,
                    'improvement': optimized_analysis['quality_score'] - audio_analysis['quality_score']
                },
                'optimized_at': datetime.now().isoformat()
            }

        except Exception as e:
            worker_logger.error(f"音频质量优化失败: {e}")
            raise

    async def _select_voice_config(self, voice_options: Dict[str, Any]) -> VoiceConfig:
        """选择合适的语音配置"""
        # 从可用声音中选择
        available_voices = await self.tts_router.get_available_voices()

        if not available_voices:
            raise Exception("没有可用的语音配置")

        # 根据用户偏好选择
        preferred_language = voice_options.get('language', 'zh-CN')
        preferred_gender = voice_options.get('gender', 'female')
        preferred_voice_id = voice_options.get('voice_id')

        # 如果指定了特定的语音ID
        if preferred_voice_id:
            for voice in available_voices:
                if voice.voice_id == preferred_voice_id:
                    return voice

        # 根据语言和性别筛选
        filtered_voices = []
        for voice in available_voices:
            if preferred_language.startswith(voice.language.split('-')[0]):
                if not preferred_gender or voice.gender == preferred_gender:
                    filtered_voices.append(voice)

        if filtered_voices:
            return filtered_voices[0]

        # 如果没有完全匹配的，返回第一个可用的
        return available_voices[0]

    def _configure_audio_settings(self, audio_options: Dict[str, Any]) -> AudioSettings:
        """配置音频设置"""
        return AudioSettings(
            format=audio_options.get('format', self.default_audio_settings.format),
            sample_rate=audio_options.get('sample_rate', self.default_audio_settings.sample_rate),
            speed=audio_options.get('speed', self.default_audio_settings.speed),
            volume=audio_options.get('volume', self.default_audio_settings.volume)
        )

    def _prepare_audio_segments(
        self,
        slides: List[Dict[str, Any]],
        voice_options: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """准备音频段落"""
        segments = []
        content_source = voice_options.get('content_source', 'speaker_notes')  # 'speaker_notes' 或 'bullet_points'

        for i, slide in enumerate(slides):
            # 根据选择的内容源提取文本
            if content_source == 'speaker_notes':
                text_content = slide.get('speaker_notes', '')
            else:
                bullet_points = slide.get('bullet_points', [])
                text_content = '. '.join(bullet_points) + '.'

            # 如果没有内容，使用标题
            if not text_content.strip():
                text_content = slide.get('title', f'幻灯片 {i+1}')

            # 添加幻灯片间的暂停提示
            if voice_options.get('add_slide_transitions', True):
                if i > 0:
                    text_content = f"下一张幻灯片。{text_content}"

            segments.append({
                'slide_index': i,
                'title': slide.get('title', f'幻灯片 {i+1}'),
                'text': text_content,
                'duration_estimate': self._estimate_audio_duration(text_content)
            })

        return segments

    async def _synthesize_single_segment(
        self,
        segment: Dict[str, Any],
        voice_config: VoiceConfig,
        audio_settings: AudioSettings,
        segment_index: int
    ) -> AudioResult:
        """合成单个音频段"""
        try:
            result = await self.tts_router.execute_with_fallback(
                'synthesize_speech',
                segment['text'],
                voice_config,
                audio_settings
            )

            # 添加段落信息到结果
            result.metadata['segment_index'] = segment_index
            result.metadata['slide_title'] = segment['title']

            return result

        except Exception as e:
            worker_logger.error(
                f"音频段合成失败: {segment['title']}",
                extra={"segment_title": segment['title'], "error": str(e)}
            )
            raise

    async def _combine_audio_segments(
        self,
        segments: List[AudioResult],
        audio_settings: AudioSettings,
        audio_options: Dict[str, Any]
    ) -> AudioResult:
        """合并音频段"""
        if len(segments) == 1:
            return segments[0]

        # 提取音频文件路径
        audio_files = [segment.audio_file_path for segment in segments]

        # 设置段间静音时长
        silence_duration = audio_options.get('silence_between_slides', 1.0)

        # 使用TTS提供商的音频合并功能
        combined_result = await self.tts_router.execute_with_fallback(
            'combine_audio_files',
            audio_files,
            audio_settings,
            silence_duration
        )

        return combined_result

    def _generate_audio_timeline(
        self,
        audio_segments: List[AudioResult],
        text_segments: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """生成音频时间轴"""
        timeline = []
        current_time = 0.0

        for i, (audio_segment, text_segment) in enumerate(zip(audio_segments, text_segments)):
            timeline.append({
                'slide_index': text_segment['slide_index'],
                'slide_title': text_segment['title'],
                'start_time': round(current_time, 2),
                'end_time': round(current_time + audio_segment.duration_seconds, 2),
                'duration': round(audio_segment.duration_seconds, 2),
                'audio_file': audio_segment.audio_file_path
            })
            current_time += audio_segment.duration_seconds

        return timeline

    def _split_long_text(self, text: str, max_length: int = 3000) -> List[str]:
        """分割长文本"""
        if len(text) <= max_length:
            return [text]

        segments = []
        sentences = text.split('。')
        current_segment = ""

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            if len(current_segment + sentence + '。') <= max_length:
                current_segment += sentence + '。'
            else:
                if current_segment:
                    segments.append(current_segment.strip())
                current_segment = sentence + '。'

        if current_segment:
            segments.append(current_segment.strip())

        return segments

    def _estimate_audio_duration(self, text: str) -> float:
        """估算音频时长"""
        # 基于文本长度估算（中文约150字/分钟，英文约180词/分钟）
        char_count = len(text)
        chinese_chars = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')

        if chinese_chars > char_count * 0.3:  # 主要是中文
            duration = (char_count / 150) * 60  # 150字/分钟
        else:  # 主要是英文
            word_count = len(text.split())
            duration = (word_count / 180) * 60  # 180词/分钟

        return max(1.0, duration)  # 最少1秒

    async def _analyze_audio_quality(self, audio_file_path: str) -> Dict[str, Any]:
        """分析音频质量"""
        # 基础音频质量分析
        try:
            file_size = os.path.getsize(audio_file_path)

            # 简单的质量评估（实际项目中可能需要更复杂的音频分析）
            quality_score = 0.8  # 默认质量评分

            # 基于文件大小的简单评估
            if file_size < 1000:  # 文件太小可能有问题
                quality_score = 0.3
            elif file_size > 1000000:  # 文件很大，质量可能较好
                quality_score = 0.9

            return {
                'quality_score': quality_score,
                'file_size_bytes': file_size,
                'analysis_method': 'basic',
                'analyzed_at': datetime.now().isoformat()
            }

        except Exception as e:
            worker_logger.warning(f"音频质量分析失败: {e}")
            return {
                'quality_score': 0.5,
                'file_size_bytes': 0,
                'analysis_method': 'fallback',
                'error': str(e)
            }

    async def _apply_audio_optimization(
        self,
        audio_file_path: str,
        optimization_options: Dict[str, Any]
    ) -> str:
        """应用音频优化"""
        # 创建优化后的文件路径
        file_path = Path(audio_file_path)
        optimized_path = file_path.parent / f"{file_path.stem}_optimized{file_path.suffix}"

        try:
            # 简单的音频优化（实际项目中可能需要使用音频处理库）
            # 这里只是复制文件作为占位符
            import shutil
            shutil.copy2(audio_file_path, optimized_path)

            worker_logger.info(f"音频优化完成: {optimized_path}")
            return str(optimized_path)

        except Exception as e:
            worker_logger.error(f"音频优化失败: {e}")
            # 如果优化失败，返回原文件
            return audio_file_path

    # 数据转换辅助方法
    def _voice_config_to_dict(self, voice_config: VoiceConfig) -> Dict[str, Any]:
        """将VoiceConfig转换为字典"""
        return {
            'voice_id': voice_config.voice_id,
            'name': voice_config.name,
            'gender': voice_config.gender,
            'language': voice_config.language,
            'description': voice_config.description,
            'sample_rate': voice_config.sample_rate
        }

    def _audio_settings_to_dict(self, audio_settings: AudioSettings) -> Dict[str, Any]:
        """将AudioSettings转换为字典"""
        return {
            'format': audio_settings.format,
            'sample_rate': audio_settings.sample_rate,
            'speed': audio_settings.speed,
            'volume': audio_settings.volume
        }

    def _audio_result_to_dict(self, audio_result: AudioResult) -> Dict[str, Any]:
        """将AudioResult转换为字典"""
        return {
            'audio_file_path': audio_result.audio_file_path,
            'duration_seconds': audio_result.duration_seconds,
            'file_size_bytes': audio_result.file_size_bytes,
            'format': audio_result.format,
            'sample_rate': audio_result.sample_rate,
            'channels': audio_result.channels,
            'text_length': audio_result.text_length,
            'voice_used': audio_result.voice_used,
            'provider_cost': audio_result.provider_cost,
            'metadata': audio_result.metadata
        }