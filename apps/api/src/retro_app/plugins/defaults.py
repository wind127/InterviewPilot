from __future__ import annotations

import ast
from difflib import SequenceMatcher
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx

from retro_app.core.config import settings
from retro_app.services.report_notes import practice_report


def _extract_audio_if_possible(video_path: str) -> str:
    """Return audio path if ffmpeg extraction succeeds, otherwise original video path."""
    ffmpeg = settings.ffmpeg_bin
    if not shutil.which(ffmpeg):
        return video_path

    src = Path(video_path)
    out_dir = src.parent / (src.stem + '_audio')
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / 'audio.wav'

    cmd = [ffmpeg, '-y', '-i', str(src), '-vn', '-ac', '1', '-ar', '16000', str(out_path)]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        if out_path.exists():
            return str(out_path)
    except Exception:
        pass

    return video_path


def _guess_speaker(text: str, _idx: int) -> str:
    cleaned = (text or '').strip()
    if not cleaned:
        return 'candidate'

    if '?' in cleaned or '？' in cleaned:
        return 'interviewer'

    if re.match(r'^(请|你|能否|可以|如何|为什么|怎么|谈谈|那你|我想问|方便说|介绍一下)', cleaned):
        return 'interviewer'

    if any(token in cleaned for token in ('吗', '呢', '是不是', '能不能', '为何')):
        return 'interviewer'

    return 'candidate'


def _merge_adjacent_segments(rows: list[dict[str, Any]], max_gap_sec: int = 2) -> list[dict[str, Any]]:
    if not rows:
        return rows

    merged: list[dict[str, Any]] = [rows[0].copy()]
    for row in rows[1:]:
        last = merged[-1]
        same_speaker = row['speaker'] == last['speaker']
        close_in_time = int(row['start_sec']) <= int(last['end_sec']) + max_gap_sec
        if same_speaker and close_in_time:
            if row.get('timing_estimated'):
                last['timing_estimated'] = True
            last['end_sec'] = max(int(last['end_sec']), int(row['end_sec']))
            last['text'] = f"{str(last['text']).strip()} {str(row['text']).strip()}".strip()
        else:
            merged.append(row.copy())
    return merged


def _normalize_segments(raw_segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, seg in enumerate(raw_segments):
        text = str(seg.get('text', '')).strip()
        if not text:
            continue
        raw_start = seg.get('start', seg.get('start_sec'))
        raw_end = seg.get('end', seg.get('end_sec'))
        start = int(float(raw_start or 0))
        end = int(float(raw_end or (start + 5)))
        speaker = str(seg.get('speaker') or _guess_speaker(text, idx))
        rows.append({'speaker': speaker, 'start_sec': start, 'end_sec': max(end, start + 1), 'text': text})
        if raw_start is None or not raw_end or end <= start or seg.get('timing_estimated'):
            rows[-1]['timing_estimated'] = True

    if rows:
        return _merge_adjacent_segments(rows)

    return [
        {
            'speaker': 'interviewer',
            'start_sec': 0,
            'end_sec': 10,
            'text': '请简单概述这场面试。',
        },
        {
            'speaker': 'candidate',
            'start_sec': 11,
            'end_sec': 60,
            'text': '未获取到有效转写片段。',
        },
    ]


def _segments_from_text_blob(text: str) -> list[dict[str, Any]]:
    compact = re.sub(r'\s+', ' ', text).strip()
    if not compact:
        return []

    parts = [p.strip() for p in re.split(r'(?<=[.!?！？。])\s*', compact) if p.strip()]
    if not parts:
        parts = [compact]

    rows: list[dict[str, Any]] = []
    cursor = 0
    for idx, part in enumerate(parts):
        length_hint = max(4, min(20, len(part) // 8 + 4))
        rows.append(
            {
                'speaker': _guess_speaker(part, idx),
                'start_sec': cursor,
                'end_sec': cursor + length_hint,
                'timing_estimated': True,
                'text': part,
            }
        )
        cursor += length_hint
    return _merge_adjacent_segments(rows)


class DummyLLMProvider:
    def __init__(self) -> None:
        self.last_backend = 'dummy'

    def generate_followups(self, question: str, answer: str, context: dict) -> list[str]:
        self.last_backend = 'dummy'
        followups = [
            f'你在这个问题里做了哪些技术取舍：{question}？',
            '如果放到生产环境，你会用哪些指标验证效果？',
            '如果约束条件变化，你会优先重构哪一部分？',
        ]
        if len(answer.strip()) < 30:
            followups.insert(0, '请补充更具体的架构细节和实现路径。')
        return followups


class OpenAICompatibleLLMProvider:
    def __init__(self, fallback: DummyLLMProvider) -> None:
        self._fallback = fallback
        self.last_backend = 'unknown'
        self.last_error = ''

    def _is_ready(self) -> bool:
        ready = bool(settings.api_key.strip()) and bool(settings.api_base.strip())
        if not ready:
            self.last_error = 'api_key or api_base is empty'
        return ready

    def _chat_json(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.3,
        response_format: dict[str, Any] | None = None,
    ) -> str | None:
        if not self._is_ready():
            self.last_backend = 'fallback-no-key'
            return None

        url = settings.api_base.rstrip('/') + '/chat/completions'
        payload: dict[str, Any] = {
            'model': settings.llm_model,
            'messages': messages,
            'temperature': temperature,
        }
        if response_format:
            payload['response_format'] = response_format
        headers = {
            'Authorization': f'Bearer {settings.api_key}',
            'Content-Type': 'application/json',
        }

        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            self.last_backend = 'cloud-openai-compatible'
            self.last_error = ''
            return data['choices'][0]['message']['content']
        except Exception as exc:
            self.last_backend = 'fallback-cloud-error'
            self.last_error = str(exc)
            return None

    def generate_followups(self, question: str, answer: str, context: dict[str, Any]) -> list[str]:
        prompt = (
            'Generate exactly 3 follow-up interview questions based on the candidate answer. '
            'Return JSON: {"followups": ["...", "...", "..."]}.\n\n'
            f'Question: {question}\nAnswer: {answer}\n'
        )
        content = self._chat_json(
            [
                {'role': 'system', 'content': 'You are a senior technical interviewer.'},
                {'role': 'user', 'content': prompt},
            ]
        )
        if not content:
            return self._fallback.generate_followups(question, answer, context)

        try:
            parsed = json.loads(content)
            if isinstance(parsed, dict) and isinstance(parsed.get('followups'), list):
                cleaned = [str(item).strip() for item in parsed['followups'] if str(item).strip()]
                if cleaned:
                    return cleaned[:5]
        except Exception:
            pass

        return self._fallback.generate_followups(question, answer, context)


class DummyASRProvider:
    def __init__(self) -> None:
        self.last_backend = 'dummy'
        self.last_error = ''

    def transcribe(self, file_path: str) -> list[dict]:
        self.last_backend = 'dummy'
        self.last_error = 'using dummy ASR fallback output'
        stem = Path(file_path).stem
        return [
            {
                'speaker': 'interviewer',
                'start_sec': 0,
                'end_sec': 12,
                'text': f'请介绍一下你在 {stem} 这场面试中提到的核心项目。',
            },
            {
                'speaker': 'candidate',
                'start_sec': 13,
                'end_sec': 60,
                'text': '我做了一个后端服务，使用异步处理并重点优化了稳定性。',
            },
            {
                'speaker': 'interviewer',
                'start_sec': 61,
                'end_sec': 82,
                'text': '你是怎么处理幂等性和大文件任务的？',
            },
            {
                'speaker': 'candidate',
                'start_sec': 83,
                'end_sec': 150,
                'text': '我通过文件哈希做幂等校验，并用分阶段重试的队列任务来处理大文件。',
            },
        ]


class LocalFasterWhisperASRProvider:
    """Local ASR using faster-whisper; does not rely on whisper CLI."""

    def __init__(self, fallback: DummyASRProvider | None = None) -> None:
        self.last_backend = 'not-run'
        self.last_error = ''
        self._model = None
        self._model_loaded = False
        self._fallback = fallback

    def _load_model(self):
        if self._model_loaded:
            return self._model

        self._model_loaded = True
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as exc:
            self.last_backend = 'unavailable-faster-whisper-lib'
            self.last_error = f'cannot import faster_whisper: {exc}'
            return None

        try:
            cache_root = Path(settings.local_model_cache_dir).resolve()
            cache_root.mkdir(parents=True, exist_ok=True)
            self._model = WhisperModel(
                settings.local_asr_model,
                device=settings.local_asr_device,
                compute_type='int8',
                download_root=str(cache_root),
            )
            self.last_backend = f'local-faster-whisper:{settings.local_asr_model}'
            self.last_error = ''
            return self._model
        except Exception as exc:
            self.last_backend = 'faster-whisper-init-error'
            self.last_error = f'faster-whisper init failed: {exc}'
            self._model = None
            return None

    def _fallback_transcribe(self, file_path: str, reason: str = '') -> list[dict]:
        if self._fallback is None:
            return []
        self.last_backend = 'fallback-dummy'
        if reason:
            self.last_error = reason
        elif not self.last_error:
            self.last_error = 'faster-whisper fallback triggered'
        return self._fallback.transcribe(file_path)

    def transcribe(self, file_path: str) -> list[dict]:
        model = self._load_model()
        if model is None:
            return self._fallback_transcribe(file_path, self.last_error or 'faster-whisper model unavailable')

        try:
            segments, _info = model.transcribe(
                file_path,
                language=settings.asr_language or None,
                vad_filter=True,
            )
            if segments is None:
                self.last_backend = 'faster-whisper-empty'
                self.last_error = 'faster-whisper returned empty segments iterator'
                return self._fallback_transcribe(file_path, self.last_error)

            raw_segments: list[dict[str, Any]] = []
            for seg in segments:
                text = str(getattr(seg, 'text', '') or '').strip()
                if not text:
                    continue
                raw_segments.append(
                    {
                        'start': getattr(seg, 'start', None),
                        'end': getattr(seg, 'end', None),
                        'text': text,
                    }
                )
            if raw_segments:
                self.last_backend = f'local-faster-whisper:{settings.local_asr_model}'
                self.last_error = ''
                return _normalize_segments(raw_segments)
        except Exception as exc:
            self.last_backend = 'faster-whisper-transcribe-error'
            self.last_error = f'faster-whisper transcribe failed: {exc}'
            return self._fallback_transcribe(file_path, self.last_error)

        self.last_backend = 'faster-whisper-empty'
        self.last_error = 'faster-whisper produced no non-empty transcript segments'
        return self._fallback_transcribe(file_path, self.last_error)


class LocalWhisperCliASRProvider:
    """Try local whisper CLI first. If unavailable, return None and let caller fallback."""

    def __init__(self) -> None:
        self.last_backend = 'not-run'
        self.last_error = ''

    def transcribe(self, file_path: str) -> list[dict] | None:
        whisper = settings.whisper_cli_bin
        if not shutil.which(whisper):
            self.last_backend = 'unavailable-whisper-cli'
            self.last_error = f'whisper cli not found: {whisper}'
            return None

        audio_path = _extract_audio_if_possible(file_path)
        output_dir = Path(audio_path).parent / (Path(file_path).stem + '_whisper')
        output_dir.mkdir(parents=True, exist_ok=True)

        cmd = [
            whisper,
            audio_path,
            '--model',
            settings.local_asr_model,
            '--task',
            'transcribe',
            '--output_format',
            'json',
            '--output_dir',
            str(output_dir),
            '--language',
            settings.asr_language,
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            json_path = output_dir / (Path(audio_path).stem + '.json')
            if not json_path.exists():
                self.last_backend = 'whisper-cli-no-json'
                self.last_error = f'whisper cli output json not found: {json_path}'
                return None

            payload = json.loads(json_path.read_text(encoding='utf-8'))
            text = (payload.get('text') or '').strip()
            segments = payload.get('segments') or []
            if isinstance(segments, list) and segments:
                rows = _normalize_segments(segments)
                if rows:
                    self.last_backend = f'local-whisper-cli:{settings.local_asr_model}'
                    self.last_error = ''
                    return rows
            if text:
                rows = _segments_from_text_blob(text)
                if rows:
                    self.last_backend = f'local-whisper-cli:{settings.local_asr_model}'
                    self.last_error = ''
                    return rows
        except Exception as exc:
            self.last_backend = 'whisper-cli-error'
            self.last_error = f'whisper cli transcribe failed: {exc}'
            return None

        self.last_backend = 'whisper-cli-empty'
        self.last_error = 'whisper cli produced empty transcript output'
        return None



class DummyOCRProvider:
    def __init__(self) -> None:
        self.last_backend = 'dummy'

    def extract_text(self, file_path: str, anchors: list[str]) -> list[dict]:
        self.last_backend = 'dummy'
        return [
            {
                'anchor': anchor,
                'text': '代码片段：异步 worker + 重试 + 证据链接'
            }
            for anchor in anchors
        ]


class TesseractOCRProvider:
    def __init__(self, fallback: DummyOCRProvider) -> None:
        self._fallback = fallback
        self.last_backend = 'unknown'

    def extract_text(self, file_path: str, anchors: list[str]) -> list[dict]:
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            if settings.tesseract_bin.strip():
                pytesseract.pytesseract.tesseract_cmd = settings.tesseract_bin
        except Exception:
            self.last_backend = 'fallback-no-libs'
            return self._fallback.extract_text(file_path, anchors)

        outputs = []
        for anchor in anchors:
            p = Path(anchor)
            if p.exists() and p.suffix.lower() in {'.png', '.jpg', '.jpeg'}:
                try:
                    text = pytesseract.image_to_string(Image.open(p)).strip()
                    outputs.append({'anchor': anchor, 'text': text or '[no text recognized]'})
                except Exception:
                    outputs.append({'anchor': anchor, 'text': '[ocr failed]'})
            else:
                outputs.append({'anchor': anchor, 'text': '[anchor not image path]'})

        if not outputs:
            self.last_backend = 'fallback-empty'
            return self._fallback.extract_text(file_path, anchors)
        self.last_backend = 'tesseract'
        return outputs


class SimpleResumeParser:
    def parse(self, file_path: str) -> dict:
        data = {'summary': '', 'sections': [], 'topics': []}
        raw_text = ''
        try:
            from pypdf import PdfReader  # type: ignore

            reader = PdfReader(file_path)
            raw_text = '\n'.join(page.extract_text() or '' for page in reader.pages)
        except Exception:
            raw_text = Path(file_path).stem.replace('_', ' ')

        compact = re.sub(r'\s+', ' ', raw_text).strip()
        summary = compact[:280] if compact else '简历解析使用了回退模式。'

        topics = []
        for token in ['python', 'java', 'go', 'backend', 'database', 'redis', 'rag', 'llm', 'agent', 'fastapi']:
            if token.lower() in compact.lower():
                topics.append(token)
        if not topics:
            topics = ['backend', 'system-design']

        data['summary'] = summary
        data['topics'] = topics
        data['sections'] = [
            {'resume_section_id': 'project-1', 'title': '项目经历', 'text': summary},
            {'resume_section_id': 'skills', 'title': '技术栈', 'text': ', '.join(topics)},
        ]
        return data


class SimpleFrameSampler:
    def __init__(self) -> None:
        self.last_backend = 'simple'

    def sample(self, file_path: str) -> list[str]:
        self.last_backend = 'simple'
        return settings.keyframe_stamp_list


class FFmpegFrameSampler:
    def __init__(self, fallback: SimpleFrameSampler) -> None:
        self._fallback = fallback
        self.last_backend = 'unknown'

    def sample(self, file_path: str) -> list[str]:
        ffmpeg = settings.ffmpeg_bin
        if not shutil.which(ffmpeg):
            self.last_backend = 'fallback-no-ffmpeg'
            return self._fallback.sample(file_path)

        recording = Path(file_path)
        out_dir = recording.parent / (recording.stem + '_frames')
        out_dir.mkdir(parents=True, exist_ok=True)

        anchors = []
        for idx, stamp in enumerate(settings.keyframe_stamp_list, start=1):
            out_path = out_dir / f'frame_{idx}.png'
            cmd = [ffmpeg, '-y', '-ss', stamp, '-i', str(recording), '-frames:v', '1', str(out_path)]
            try:
                subprocess.run(cmd, check=True, capture_output=True)
                if out_path.exists():
                    anchors.append(str(out_path))
            except Exception:
                continue

        if anchors:
            self.last_backend = 'ffmpeg'
            return anchors

        self.last_backend = 'fallback-ffmpeg-error'
        return self._fallback.sample(file_path)


class RuleQAStructurer:
    def __init__(self) -> None:
        self.last_backend = 'rule-qa-builder'

    def structure(self, segments: list[dict], context: dict[str, Any]) -> list[dict]:
        from retro_app.services.structuring import build_qa_pairs

        self.last_backend = 'rule-qa-builder'
        return build_qa_pairs(segments)


class LLMOrRuleQAStructurer:
    ALLOWED_TOPICS = {'general', 'backend', 'database', 'system-design', 'reliability', 'rag'}

    def __init__(self, llm_provider: OpenAICompatibleLLMProvider, fallback: RuleQAStructurer) -> None:
        self._llm_provider = llm_provider
        self._fallback = fallback
        self.last_backend = 'unknown'

    @staticmethod
    def _extract_json(text: str) -> dict | None:
        candidate = (text or '').strip()
        if not candidate:
            return None

        fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", candidate, re.I)
        if fenced:
            candidate = fenced.group(1).strip()

        payloads = [candidate]
        if '{' in candidate and '}' in candidate:
            payloads.append(candidate[candidate.find('{') : candidate.rfind('}') + 1])

        for payload in payloads:
            if not payload:
                continue

            for direct in (payload, payload.strip()):
                if not direct:
                    continue
                try:
                    parsed = json.loads(direct, strict=False)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass

            normalized = payload
            normalized = normalized.replace('“', '"').replace('”', '"')
            normalized = normalized.replace('‘', "'").replace('’', "'")
            normalized = re.sub(r'/\*[\s\S]*?\*/', '', normalized)
            normalized = re.sub(r'//.*', '', normalized)
            normalized = re.sub(r',\s*([}\]])', r'\1', normalized)
            normalized = normalized.strip()

            candidates = [normalized]
            balanced = re.sub(r',\s*$', '', normalized)
            miss_list = max(0, balanced.count('[') - balanced.count(']'))
            miss_obj = max(0, balanced.count('{') - balanced.count('}'))
            if miss_list or miss_obj:
                candidates.append(balanced + (']' * miss_list) + ('}' * miss_obj))

            for repaired in candidates:
                if not repaired:
                    continue
                try:
                    parsed = json.loads(repaired, strict=False)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass

            literal_candidate = re.sub(r'\bnull\b', 'None', candidates[-1], flags=re.I)
            literal_candidate = re.sub(r'\btrue\b', 'True', literal_candidate, flags=re.I)
            literal_candidate = re.sub(r'\bfalse\b', 'False', literal_candidate, flags=re.I)
            try:
                parsed = ast.literal_eval(literal_candidate)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                continue

        return None

    @staticmethod
    def _compact_segments(segments: list[dict], max_chars: int = 24000, max_items: int = 600) -> list[dict]:
        compact: list[dict] = []
        consumed = 0
        for seg in segments[:max_items]:
            row = {
                'speaker': str(seg.get('speaker', 'candidate')),
                'start_sec': int(float(seg.get('start_sec', seg.get('start', 0)) or 0)),
                'end_sec': int(float(seg.get('end_sec', seg.get('end', 0)) or 0)),
                'text': str(seg.get('text', '')).strip(),
            }
            if not row['text']:
                continue
            chunk = json.dumps(row, ensure_ascii=False)
            consumed += len(chunk)
            if consumed > max_chars:
                break
            compact.append(row)
        return compact

    @staticmethod
    def _chunk_segments(
        compact_segments: list[dict],
        max_chunk_chars: int = 6500,
        max_chunk_items: int = 45,
        overlap_items: int = 8,
        max_chunks: int = 6,
    ) -> list[list[dict]]:
        if not compact_segments:
            return []

        chunks: list[list[dict]] = []
        step = max(1, max_chunk_items - overlap_items)
        cursor = 0
        while cursor < len(compact_segments) and len(chunks) < max_chunks:
            chunk: list[dict] = []
            consumed = 0
            for row in compact_segments[cursor : cursor + max_chunk_items]:
                size = len(json.dumps(row, ensure_ascii=False))
                if chunk and consumed + size > max_chunk_chars:
                    break
                chunk.append(row)
                consumed += size
            if not chunk:
                break
            chunks.append(chunk)
            cursor += step
        return chunks

    @staticmethod
    def _compact_text_for_match(text: str) -> str:
        return re.sub(r'[^0-9a-zA-Z一-鿿]+', '', (text or '')).lower()

    @classmethod
    def _is_grounded(cls, text: str, transcript_compact: str) -> bool:
        compact = cls._compact_text_for_match(text)
        if len(compact) < 4:
            return False
        if compact in transcript_compact:
            return True

        head = compact[:24]
        tail = compact[-24:]
        return head in transcript_compact or tail in transcript_compact

    @classmethod
    def _pair_signature(cls, pair: dict[str, Any]) -> str:
        question = cls._compact_text_for_match(str(pair.get('question', '')))
        answer = cls._compact_text_for_match(str(pair.get('answer', '')))
        return f'{question[:56]}::{answer[:96]}'

    @classmethod
    def _is_similar_pair(cls, left: dict[str, Any], right: dict[str, Any]) -> bool:
        lq = cls._compact_text_for_match(str(left.get('question', '')))
        rq = cls._compact_text_for_match(str(right.get('question', '')))
        if not lq or not rq:
            return False
        q_ratio = SequenceMatcher(None, lq, rq).ratio()
        if q_ratio >= 0.86:
            return True
        if lq in rq or rq in lq:
            return True
        return False

    @classmethod
    def _dedupe_pairs(cls, pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        deduped: list[dict[str, Any]] = []
        signatures: set[str] = set()
        for row in sorted(pairs, key=lambda p: int(p.get('start_sec', 0) or 0)):
            sig = cls._pair_signature(row)
            if not sig or sig in signatures:
                continue
            if any(cls._is_similar_pair(row, old) for old in deduped):
                continue
            signatures.add(sig)
            deduped.append(row)
        return deduped[:60]

    def _normalize_pair_row(
        self,
        row: dict[str, Any],
        transcript_compact: str,
        default_start: int,
        default_end: int,
    ) -> dict[str, Any] | None:
        question = str(row.get('question', '')).strip()
        answer = str(row.get('answer', '')).strip()
        if len(question) < 3 or len(answer) < 6:
            return None
        if not self._is_grounded(question, transcript_compact):
            return None
        if not self._is_grounded(answer, transcript_compact):
            return None

        topic = str(row.get('topic_tag', 'general')).strip() or 'general'
        if topic not in self.ALLOWED_TOPICS:
            topic = 'general'

        try:
            start_sec = int(float(row.get('start_sec', default_start) or default_start))
        except Exception:
            start_sec = default_start
        try:
            end_sec = int(float(row.get('end_sec', default_end) or default_end))
        except Exception:
            end_sec = default_end
        if end_sec <= start_sec:
            end_sec = start_sec + 1

        return {
            'question': question,
            'answer': answer,
            'topic_tag': topic,
            'start_sec': start_sec,
            'end_sec': end_sec,
        }

    def _extract_pairs_from_chunk(self, chunk: list[dict], chunk_index: int, chunk_count: int) -> tuple[list[dict[str, Any]], str]:
        prompt = (
            '请从转写片段中提取真实问答，必须覆盖该片段中的全部明确问答（含追问）。返回严格 JSON。\n'
            'JSON schema: {"qa_pairs":[{"question":"...","answer":"...","topic_tag":"general","start_sec":0,"end_sec":10}]}\n'
            '规则：\n'
            '1) 问题和回答都必须直接来自原文，不要总结改写，不要臆造。\n'
            '2) 每个 question 只保留面试官提问本身，不要混入回答内容。\n'
            '3) answer 仅保留候选人回答，直到下一个问题前结束。\n'
            '4) topic_tag 仅可取 general/backend/database/system-design/reliability/rag。\n'
            '5) 输出简体中文。\n'
            f'chunk_index={chunk_index}/{chunk_count}\n'
            f'transcript={json.dumps(chunk, ensure_ascii=False)}\n'
        )

        raw = self._llm_provider._chat_json(
            [
                {'role': 'system', 'content': '你是面试转写问答抽取器，只输出 JSON。'},
                {'role': 'user', 'content': prompt},
            ],
            temperature=0.0,
            response_format={'type': 'json_object'},
        )

        llm_backend = str(getattr(self._llm_provider, 'last_backend', 'unknown') or 'unknown')
        if not raw:
            return [], f'no-response:{llm_backend}'

        parsed = self._extract_json(raw)
        if not parsed:
            repair_prompt = (
                '把下面内容修复为严格 JSON 对象，且字段保持原样。\n'
                'schema: {"qa_pairs":[{"question":"...","answer":"...","topic_tag":"general","start_sec":0,"end_sec":10}]}\n\n'
                f'bad_output={raw}'
            )
            repaired = self._llm_provider._chat_json(
                [
                    {'role': 'system', 'content': '你是 JSON 修复助手，只输出 JSON。'},
                    {'role': 'user', 'content': repair_prompt},
                ],
                temperature=0.0,
                response_format={'type': 'json_object'},
            )
            repair_backend = str(getattr(self._llm_provider, 'last_backend', llm_backend) or llm_backend)
            parsed = self._extract_json(repaired or '') if repaired else None
            if not parsed:
                return [], f'invalid-json:{llm_backend}+repair:{repair_backend}'
            llm_backend = f'{llm_backend}+repair:{repair_backend}'

        raw_pairs = parsed.get('qa_pairs')
        if not isinstance(raw_pairs, list):
            return [], f'missing-qa-pairs:{llm_backend}'

        transcript_compact = self._compact_text_for_match(' '.join(seg.get('text', '') for seg in chunk))
        default_start = int(chunk[0].get('start_sec', 0) or 0)
        default_end = int(chunk[-1].get('end_sec', default_start + 1) or (default_start + 1))
        cleaned: list[dict[str, Any]] = []
        for row in raw_pairs:
            if not isinstance(row, dict):
                continue
            normalized = self._normalize_pair_row(row, transcript_compact, default_start, default_end)
            if normalized:
                cleaned.append(normalized)

        return self._dedupe_pairs(cleaned), llm_backend

    def _merge_with_fallback(self, llm_pairs: list[dict[str, Any]], segments: list[dict], context: dict[str, Any]) -> list[dict[str, Any]]:
        fallback_pairs = self._fallback.structure(segments, context)
        if not fallback_pairs:
            return self._dedupe_pairs(llm_pairs)

        merged = list(llm_pairs)
        for row in fallback_pairs:
            if not isinstance(row, dict):
                continue
            if any(self._is_similar_pair(row, old) for old in merged):
                continue
            merged.append(row)
        return self._dedupe_pairs(merged)

    def structure(self, segments: list[dict], context: dict[str, Any]) -> list[dict]:
        compact = self._compact_segments(segments)
        if not compact:
            self.last_backend = 'rule-fallback-empty-segments'
            return self._fallback.structure(segments, context)

        chunks = self._chunk_segments(compact)
        if not chunks:
            self.last_backend = 'rule-fallback-empty-chunks'
            return self._fallback.structure(segments, context)

        all_pairs: list[dict[str, Any]] = []
        chunk_backends: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            chunk_pairs, backend = self._extract_pairs_from_chunk(chunk, idx, len(chunks))
            chunk_backends.append(backend)
            all_pairs.extend(chunk_pairs)

        merged = self._merge_with_fallback(self._dedupe_pairs(all_pairs), segments, context)
        if merged:
            backend_desc = '|'.join(chunk_backends)
            self.last_backend = f'llm-qa-structurer:{backend_desc}'
            return merged

        self.last_backend = f'rule-fallback:empty-after-merge:{"|".join(chunk_backends)}'
        return self._fallback.structure(segments, context)


class SimpleReportSynthesizer:

    def __init__(self) -> None:
        self.last_backend = 'rule'

    def synthesize(self, payload: dict) -> dict:
        self.last_backend = 'rule'
        return practice_report(payload.get('qa_pairs', []))


class LLMOrRuleReportSynthesizer:
    def __init__(self, llm_provider: OpenAICompatibleLLMProvider, fallback: SimpleReportSynthesizer) -> None:
        self._llm_provider = llm_provider
        self._fallback = fallback
        self.last_backend = 'unknown'

    def synthesize(self, payload: dict) -> dict:
        qa_pairs = payload.get('qa_pairs', [])
        if not qa_pairs:
            self.last_backend = 'rule-fallback'
            return self._fallback.synthesize(payload)
        resume = payload.get('resume', {})

        prompt = (
            'You are an interview review engine. Return strict JSON with keys: '
            'experience_digest, feedback, missing_points, improvement_actions. '
            'feedback/missing_points must be arrays of objects with title/detail/topic_tag/kind/question_index/quote. '
            'Set kind to strength only for a specific demonstrated strength, improvement for a weakness, '
            'or observation for a neutral finding. Put each point in one item. Never mix praise and criticism. '
            'Do not infer missing skills from silence. State observable behavior, not personal traits. '
            'Use improvement_actions for concrete practice, not assertions. Return empty arrays if needed. '
            'Use the original integer question_index and a verbatim continuous quote of at least six characters '
            'from that answer, not the question. Use null for both when unsupported. Never invent citations. '
            'All natural language fields must be in Simplified Chinese.\n\n'
            f'qa_pairs={json.dumps(qa_pairs, ensure_ascii=False)}\n'
            f'resume={json.dumps(resume, ensure_ascii=False)}\n'
        )

        raw = self._llm_provider._chat_json(
            [
                {'role': 'system', 'content': 'Produce concise interview review output in JSON, all prose must be Simplified Chinese.'},
                {'role': 'user', 'content': prompt},
            ],
            temperature=0.0,
            response_format={'type': 'json_object'},
        )
        if not raw:
            self.last_backend = 'rule-fallback'
            return self._fallback.synthesize(payload)

        try:
            parsed = json.loads(raw)
            if (isinstance(parsed, dict) and isinstance(parsed.get('experience_digest'), str)
                    and all(isinstance(parsed.get(key), list) for key in ('feedback', 'missing_points', 'improvement_actions'))):
                self.last_backend = 'llm-cloud'
                return parsed
        except Exception:
            pass

        self.last_backend = 'rule-fallback'
        return self._fallback.synthesize(payload)
