from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# 加载 .env 文件，把.env写进os.environ，优先使用项目根目录下的 .env，此加载不会覆盖环境中的配置
load_dotenv(PROJECT_ROOT / ".env")

API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
BASE_URL = os.getenv("OPENAI_BASE_URL", "").strip()
MODEL = os.getenv("OPENAI_MODEL", "").strip()
API_MODE = os.getenv("OPENAI_API_MODE", "chat_completions").strip().lower()
DISABLE_TRACING = os.getenv("OPENAI_DISABLE_TRACING", "true").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

# 创建输出路径
OUTPUT_DIR = Path(os.getenv("RESEARCHFLOW_OUTPUT_DIR", PROJECT_ROOT / "outputs"))
if not OUTPUT_DIR.is_absolute():
    OUTPUT_DIR = PROJECT_ROOT / OUTPUT_DIR
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CACHE_FILE = PROJECT_ROOT / "demo" / "cached_papers.json"
SKILL_FILE = PROJECT_ROOT / "skills" / "literature_review" / "SKILL.md"
MAX_RESULTS_PER_QUERY = int(os.getenv("ARXIV_MAX_RESULTS_PER_QUERY", "8"))

_SDK_CONFIGURED = False


def configure_agents_sdk() -> None:
    """Configure Agents SDK for an OpenAI-compatible aggregation platform."""
    global _SDK_CONFIGURED
    if _SDK_CONFIGURED:
        return

    if not API_KEY:
        raise RuntimeError("缺少 OPENAI_API_KEY，请在 .env 中填写第三方平台 API Key")
    if not MODEL:
        raise RuntimeError("缺少 OPENAI_MODEL，请填写第三方平台实际支持的模型 ID")
    if API_MODE not in {"chat_completions", "responses"}:
        raise RuntimeError("OPENAI_API_MODE 只能是 chat_completions 或 responses")

    from agents import (
        set_default_openai_api,
        set_default_openai_client,
        set_tracing_disabled,
    )
    from openai import AsyncOpenAI

    client_kwargs: dict[str, str] = {"api_key": API_KEY}
    if BASE_URL:
        client_kwargs["base_url"] = BASE_URL.rstrip("/")

    # 创建一个自定义的 AsyncOpenAI 客户端，用于调用第三方平台的模型接口
    custom_client = AsyncOpenAI(**client_kwargs)

    # 修改全局SDK中配置的默认客户端和API模式，确保Agents SDK使用自定义客户端进行请求
    set_default_openai_client(custom_client, use_for_tracing=False)
    set_default_openai_api(API_MODE)
    set_tracing_disabled(DISABLE_TRACING)
    _SDK_CONFIGURED = True
