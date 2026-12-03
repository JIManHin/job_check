# -*- coding: utf-8 -*-
"""config.py 的单元测试：secrets > 环境变量 > 默认值 的优先级与降级"""
import inspect
import types

import pytest

import config


class _RaisingSecrets:
    """模拟本地无 secrets.toml：任何访问都抛异常"""

    def __contains__(self, key: str) -> bool:
        raise RuntimeError("no secrets file")


def test_env_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """无 secrets 时降级到环境变量"""
    monkeypatch.setattr(config, "st", types.SimpleNamespace(secrets=_RaisingSecrets()))
    monkeypatch.setenv("LLM_API_KEY", "sk-env-test")
    monkeypatch.setenv("LLM_BASE_URL", "https://env.example/v1")
    monkeypatch.setenv("LLM_MODEL", "env-model")
    assert config.get_llm_config() == ("sk-env-test", "https://env.example/v1", "env-model")
    assert config.has_llm()


def test_secrets_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    """secrets 优先于环境变量（云端部署场景）"""
    monkeypatch.setenv("LLM_API_KEY", "sk-env")
    fake_st = types.SimpleNamespace(secrets={
        "LLM_API_KEY": "sk-secret", "LLM_BASE_URL": "https://secret.example/v1", "LLM_MODEL": "secret-model",
    })
    monkeypatch.setattr(config, "st", fake_st)
    assert config.get_llm_config() == ("sk-secret", "https://secret.example/v1", "secret-model")


def test_defaults_when_nothing_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """都没有配置：Key 为空、URL/模型用默认值，has_llm 为 False"""
    monkeypatch.setattr(config, "st", types.SimpleNamespace(secrets=_RaisingSecrets()))
    for key in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    api_key, base_url, model = config.get_llm_config()
    assert api_key == ""
    assert base_url == config.DEFAULT_BASE_URL and model == config.DEFAULT_MODEL
    assert not config.has_llm()


def test_partial_secrets_mix(monkeypatch: pytest.MonkeyPatch) -> None:
    """secrets 只配 Key：URL/模型降级到环境变量"""
    monkeypatch.setattr(config, "st", types.SimpleNamespace(secrets={"LLM_API_KEY": "sk-only-key"}))
    monkeypatch.setenv("LLM_BASE_URL", "https://env.example/v1")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    api_key, base_url, model = config.get_llm_config()
    assert api_key == "sk-only-key"
    assert base_url == "https://env.example/v1"
    assert model == config.DEFAULT_MODEL


def test_no_hardcoded_real_key() -> None:
    """config 源码不含真实 Key 特征"""
    src = inspect.getsource(config)
    assert "sk-ws-" not in src