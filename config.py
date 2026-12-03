# -*- coding: utf-8 -*-
"""config.py：配置管理模块

优先级：Streamlit secrets（云端部署）> 环境变量（本地开发）> 默认值。
所有 LLM 配置统一从这里读取，代码中禁止硬编码 API Key。
"""
import os

import streamlit as st

# 默认值：已验证可用的 OpenAI 兼容接口（无 Key 时调用会给出明确报错）
DEFAULT_BASE_URL = "https://maas.qianwenaiapi.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"


def _from_secrets(key: str) -> str:
    """从 Streamlit secrets 读取；本地无 secrets 文件时静默返回空串"""
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        # 本地开发没有 secrets.toml，访问会抛异常——属正常情况
        pass
    return ""


def get_llm_config() -> tuple[str, str, str]:
    """获取 (api_key, base_url, model)，兼容本地开发和 Streamlit Cloud"""
    api_key = _from_secrets("LLM_API_KEY") or os.getenv("LLM_API_KEY", "")
    base_url = _from_secrets("LLM_BASE_URL") or os.getenv("LLM_BASE_URL", "") or DEFAULT_BASE_URL
    model = _from_secrets("LLM_MODEL") or os.getenv("LLM_MODEL", "") or DEFAULT_MODEL
    return api_key, base_url, model


def has_llm() -> bool:
    """检查是否配置了 LLM（有无 API Key）"""
    api_key, _, _ = get_llm_config()
    return bool(api_key)