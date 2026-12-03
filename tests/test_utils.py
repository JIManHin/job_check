# -*- coding: utf-8 -*-
"""utils.py 的单元测试：技能标准化、词典映射、去重保序与退化模式"""
from pathlib import Path

import pytest

import utils
from utils import normalize_skill, normalize_skills


@pytest.fixture(autouse=True)
def _reset_skill_dict_cache():
    """每个测试结束后清空缓存，保证 monkeypatch 词典不污染其他用例"""
    yield
    utils._skill_dict_cache = None


def test_dirty_inputs() -> None:
    """各种脏写法统一映射为标准名并去重"""
    dirty = ["pytorch", "PY TORCH", "Torch", "lang chain", "LangChain", "Lang-Chain"]
    assert normalize_skills(dirty) == ["PyTorch", "LangChain"]


def test_dedup_keep_order() -> None:
    """同一技能多种写法只保留一个，且保持首次出现顺序"""
    assert normalize_skills(["python", "Python", "py"]) == ["Python"]
    assert normalize_skills(["sql", "docker", "mysql"]) == ["SQL", "Docker"]


def test_empty_and_blank() -> None:
    """空串/纯空格应被忽略"""
    assert normalize_skills(["", "   ", "python"]) == ["Python"]
    assert normalize_skill("") == ""


def test_unmapped_title_fallback() -> None:
    """词典未收录的技能：原标题化兜底"""
    assert normalize_skill("some skill") == "Some Skill"
    # 中文技能不受 title 影响
    assert normalize_skill("推荐系统") == "推荐系统"


def test_chinese_alias_mapping() -> None:
    """中文别名映射：大模型→LLM，nlp→自然语言处理"""
    assert normalize_skill("大模型") == "LLM"
    assert normalize_skill("NLP") == "自然语言处理"


def test_missing_dict_warns_not_crash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """词典缺失：打印警告但不崩溃，退化为标题化"""
    monkeypatch.setattr(utils, "SKILL_DICT_PATH", tmp_path / "absent.json")
    utils._skill_dict_cache = None
    assert normalize_skill("pytorch") == "Pytorch"
    assert "警告" in capsys.readouterr().out


def test_broken_dict_warns_not_crash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """词典损坏（非法 JSON）：打印警告但不崩溃"""
    bad = tmp_path / "skill_dict.json"
    bad.write_text("{broken json", encoding="utf-8")
    monkeypatch.setattr(utils, "SKILL_DICT_PATH", bad)
    utils._skill_dict_cache = None
    assert normalize_skill("python") == "Python"  # title 兜底恰好也是 Python
    assert "警告" in capsys.readouterr().out