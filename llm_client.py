# -*- coding: utf-8 -*-
"""llm_client.py：大模型调用统一封装（OpenAI 兼容接口）

配置全部来自环境变量，禁止硬编码 API Key：
- LLM_API_KEY：必填
- LLM_BASE_URL：默认 https://api.openai.com/v1
- LLM_MODEL：默认 gpt-4o-mini
"""
import json
import logging
import re
from pathlib import Path
from typing import Any

from openai import OpenAI

from config import get_llm_config

logger = logging.getLogger(__name__)

# 重试策略（LLM 配置统一由 config.get_llm_config 提供：secrets > 环境变量 > 默认值）
REQUEST_TIMEOUT = 30  # 单次请求超时（秒）
MAX_RETRIES = 2       # 失败后最多重试 2 次（共 3 次尝试）


def load_prompt(name: str) -> str:
    """读取 prompts/ 目录下的 prompt 模板（代码只负责读取和填变量）"""
    prompt_path = Path(__file__).parent / "prompts" / name
    return prompt_path.read_text(encoding="utf-8")


def _get_client() -> OpenAI:
    """按统一配置构造 OpenAI 兼容客户端；缺少 Key 时抛 RuntimeError"""
    api_key, base_url, _ = get_llm_config()
    if not api_key:
        raise RuntimeError("未配置 LLM_API_KEY（Streamlit secrets 或环境变量），无法调用大模型")
    return OpenAI(api_key=api_key, base_url=base_url, timeout=REQUEST_TIMEOUT)


def _extract_json(content: str) -> dict[str, Any]:
    """解析模型输出：先按整体 JSON 解析，失败则用正则提取 {...} 部分兜底"""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def call_llm_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    """调用大模型并返回解析后的 JSON dict。

    - temperature=0 保证输出稳定
    - response_format 强制 JSON 输出
    - 超时/网络/解析失败自动重试，最多 2 次；仍失败则抛 RuntimeError
    """
    client = _get_client()
    _, _, model = get_llm_config()
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                temperature=0,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            content = response.choices[0].message.content or ""
            return _extract_json(content)
        except Exception as exc:  # 网络/超时/JSON 解析失败统一重试
            last_error = exc
            logger.warning("LLM 调用第 %d 次尝试失败：%s", attempt + 1, exc)
    raise RuntimeError(f"LLM 调用失败（已重试{MAX_RETRIES}次）：{last_error}")