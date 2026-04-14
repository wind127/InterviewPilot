from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class LLMProvider(Protocol):
    def generate_followups(self, question: str, answer: str, context: dict[str, Any]) -> list[str]:
        ...


class ASRProvider(Protocol):
    def transcribe(self, file_path: str) -> list[dict[str, Any]]:
        ...


class OCRProvider(Protocol):
    def extract_text(self, file_path: str, anchors: list[str]) -> list[dict[str, Any]]:
        ...


class ResumeParser(Protocol):
    def parse(self, file_path: str) -> dict[str, Any]:
        ...


class FrameSampler(Protocol):
    def sample(self, file_path: str) -> list[str]:
        ...


class QAStructurer(Protocol):
    def structure(self, segments: list[dict[str, Any]], context: dict[str, Any]) -> list[dict[str, Any]]:
        ...


class ReportSynthesizer(Protocol):
    def synthesize(self, payload: dict[str, Any]) -> dict[str, Any]:
        ...


@dataclass(slots=True)
class PluginBundle:
    llm: LLMProvider
    asr: ASRProvider
    ocr: OCRProvider
    resume_parser: ResumeParser
    frame_sampler: FrameSampler
    qa_structurer: QAStructurer
    report_synthesizer: ReportSynthesizer
