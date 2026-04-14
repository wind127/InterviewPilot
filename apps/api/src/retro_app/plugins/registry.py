from __future__ import annotations

from retro_app.core.config import settings
from retro_app.plugins.base import PluginBundle
from retro_app.plugins.defaults import (
    DummyLLMProvider,
    OpenAICompatibleLLMProvider,
    DummyASRProvider,
    LocalFasterWhisperASRProvider,
    LocalWhisperCliASRProvider,
    DummyOCRProvider,
    TesseractOCRProvider,
    SimpleResumeParser,
    SimpleFrameSampler,
    FFmpegFrameSampler,
    RuleQAStructurer,
    LLMOrRuleQAStructurer,
    SimpleReportSynthesizer,
    LLMOrRuleReportSynthesizer,
)


class PluginRegistry:
    def __init__(self) -> None:
        dummy_llm = DummyLLMProvider()
        openai_llm = OpenAICompatibleLLMProvider(fallback=dummy_llm)

        dummy_asr = DummyASRProvider()
        local_faster_whisper = LocalFasterWhisperASRProvider(fallback=dummy_asr)
        local_whisper = LocalWhisperCliASRProvider()
        dummy_ocr = DummyOCRProvider()
        tess_ocr = TesseractOCRProvider(fallback=dummy_ocr)

        simple_sampler = SimpleFrameSampler()
        ffmpeg_sampler = FFmpegFrameSampler(fallback=simple_sampler)

        rule_qa = RuleQAStructurer()
        llm_qa = LLMOrRuleQAStructurer(llm_provider=openai_llm, fallback=rule_qa)

        simple_report = SimpleReportSynthesizer()
        llm_report = LLMOrRuleReportSynthesizer(llm_provider=openai_llm, fallback=simple_report)

        self._llm = {
            'dummy': dummy_llm,
            'openai_compatible': openai_llm,
        }
        self._asr = {
            'dummy': dummy_asr,
            'local_faster_whisper': local_faster_whisper,
            'local_whisper_cli': local_whisper,
        }
        self._ocr = {
            'dummy': dummy_ocr,
            'tesseract': tess_ocr,
        }
        self._resume_parser = {'simple': SimpleResumeParser()}
        self._frame_sampler = {
            'simple': simple_sampler,
            'ffmpeg': ffmpeg_sampler,
        }
        self._qa = {
            'rule': rule_qa,
            'llm_or_rule': llm_qa,
        }
        self._report = {
            'simple': simple_report,
            'llm_or_rule': llm_report,
        }

    @staticmethod
    def _pick(table: dict, key: str, fallback_key: str):
        return table[key] if key in table else table[fallback_key]

    def bundle(self) -> PluginBundle:
        qa_provider = settings.qa_structurer_provider

        asr_provider = settings.asr_provider
        if asr_provider == 'openai_compatible':
            asr_provider = 'local_faster_whisper'

        return PluginBundle(
            llm=self._pick(self._llm, settings.llm_provider, 'dummy'),
            asr=self._pick(self._asr, asr_provider, 'local_faster_whisper'),
            ocr=self._pick(self._ocr, settings.ocr_provider, 'dummy'),
            resume_parser=self._pick(self._resume_parser, settings.resume_parser_provider, 'simple'),
            frame_sampler=self._pick(self._frame_sampler, settings.frame_sampler_provider, 'simple'),
            qa_structurer=self._pick(self._qa, qa_provider, 'rule'),
            report_synthesizer=self._pick(self._report, settings.report_synthesizer_provider, 'simple'),
        )


registry = PluginRegistry()
