from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    # 统一读取 apps/api/.env 中以 RETRO_ 开头的环境变量。
    model_config = SettingsConfigDict(env_file='.env', env_prefix='RETRO_')

    # ------------------------------
    # 基础运行配置
    # ------------------------------
    app_name: str = 'InterviewPilot API'
    db_url: str = 'sqlite:///./data/db/app.db'
    data_dir: str = './data'
    polling_interval_seconds: float = 1.5
    cors_origins: str = 'http://localhost:5173,http://127.0.0.1:5173'
    # 上传大小上限（MB），默认支持 4GB 录屏上传。
    upload_max_mb: int = Field(default=4096, ge=10)

    # ------------------------------
    # Provider 选择
    # ------------------------------
    llm_provider: str = 'openai_compatible'
    asr_provider: str = 'local_faster_whisper'
    # OCR/关键帧配置为兼容保留项，当前主流程已不经过 keyframes/ocr 阶段。
    ocr_provider: str = 'tesseract'
    resume_parser_provider: str = 'simple'
    frame_sampler_provider: str = 'ffmpeg'
    qa_structurer_provider: str = 'llm_or_rule'
    report_synthesizer_provider: str = 'llm_or_rule'
    # 开启后，尽量要求输出来自真实转写的问答，避免模板化回退结果。
    strict_real_qa: bool = True

    # ------------------------------
    # 云端 LLM 配置（当前默认 DeepSeek）
    # ------------------------------
    api_base: str = 'https://api.deepseek.com/v1'
    api_key: str = ''
    llm_model: str = 'deepseek-flash'
    asr_model: str = 'whisper-1'
    asr_language: str = 'zh'
    llm_timeout_seconds: float = 30.0

    # ------------------------------
    # 本地工具配置
    # ------------------------------
    local_asr_model: str = 'tiny'
    local_asr_device: str = 'cpu'
    local_model_cache_dir: str = './data/models'
    ffmpeg_bin: str = 'ffmpeg'
    whisper_cli_bin: str = 'whisper'
    tesseract_bin: str = 'tesseract'
    keyframe_stamps: str = '00:00:10,00:00:40,00:01:20'

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir)

    @property
    def cors_origin_list(self) -> list[str]:
        # 将逗号分隔字符串转换成 CORS 白名单数组。
        origins = [item.strip() for item in self.cors_origins.split(',') if item.strip()]
        return origins or ['http://localhost:5173']

    @property
    def keyframe_stamp_list(self) -> list[str]:
        # 历史兼容字段：仍允许配置关键帧时间点。
        stamps = [item.strip() for item in self.keyframe_stamps.split(',') if item.strip()]
        return stamps or ['00:00:10', '00:00:40', '00:01:20']


settings = AppSettings()
