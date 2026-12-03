# -*- coding: utf-8 -*-
"""resume_parser.py 的单元测试：文本提取、技能标准化、解析主流程与容错"""
import json
from pathlib import Path
from typing import Any

import pytest

import resume_parser
import utils
from resume_parser import extract_text, normalize_skills, parse_resume
from schemas import Resume


@pytest.fixture(autouse=True)
def _reset_skill_dict_cache():
    """每个测试结束后清空词典缓存，避免 monkeypatch 的临时词典污染其他用例"""
    yield
    utils._skill_dict_cache = None


def test_extract_text_utf8(tmp_path: Path) -> None:
    """UTF-8 文本正常提取"""
    file = tmp_path / "r.txt"
    file.write_text("张三，熟悉 Python。", encoding="utf-8")
    assert extract_text(str(file)) == "张三，熟悉 Python。"


def test_extract_text_gbk(tmp_path: Path) -> None:
    """GBK 编码文本应能回退解码成功"""
    file = tmp_path / "r.txt"
    file.write_bytes("张三，熟悉 PyTorch。".encode("gbk"))
    assert "张三" in extract_text(str(file))


def test_extract_text_docx(tmp_path: Path) -> None:
    """docx 段落文本提取"""
    from docx import Document

    file = tmp_path / "r.docx"
    doc = Document()
    doc.add_paragraph("张三")
    doc.add_paragraph("技能：Python")
    doc.save(str(file))
    text = extract_text(str(file))
    assert "张三" in text and "Python" in text


def test_extract_text_missing_file() -> None:
    """文件不存在应抛 ValueError"""
    with pytest.raises(ValueError, match="文件不存在"):
        extract_text("no_such_file_12345.txt")


def test_extract_text_unsupported_format(tmp_path: Path) -> None:
    """不支持的格式应抛 ValueError"""
    file = tmp_path / "r.xlsx"
    file.write_text("x", encoding="utf-8")
    with pytest.raises(ValueError, match="不支持的文件格式"):
        extract_text(str(file))


def test_normalize_skills_basic() -> None:
    """标准化为词典标准名、去空格、去重（T3 后统一用标准名而非小写）"""
    assert normalize_skills([" Python ", "python", "SQL", ""]) == ["Python", "SQL"]


def test_normalize_skills_mapping(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """词表存在时做同义词映射，映射后仍去重"""
    dict_file = tmp_path / "skill_dict.json"
    dict_file.write_text(json.dumps({"pytorch": "PyTorch", "lang chain": "LangChain"}), encoding="utf-8")
    # 词典逻辑已抽到 utils：改 monkeypatch 目标并清空模块级缓存
    monkeypatch.setattr(utils, "SKILL_DICT_PATH", dict_file)
    utils._skill_dict_cache = None
    assert normalize_skills(["pytorch", "PyTorch ", "lang chain"]) == ["PyTorch", "LangChain"]


def test_normalize_skills_no_dict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """词表不存在时退化为标题化兜底（T3 后未命中词典用 title 而非小写）"""
    monkeypatch.setattr(utils, "SKILL_DICT_PATH", tmp_path / "absent.json")
    utils._skill_dict_cache = None
    assert normalize_skills(["PyTorch"]) == ["Pytorch"]


@pytest.fixture
def sample_txt(tmp_path: Path) -> str:
    """构造一个测试用 TXT 简历"""
    file = tmp_path / "r.txt"
    file.write_text("张三，本科，熟悉 Python。", encoding="utf-8")
    return str(file)


def test_parse_resume_success(sample_txt: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM 返回合法 JSON：正常解析，raw_text 由程序回填"""
    fake: dict[str, Any] = {
        "name": "张三", "education": "本科", "major": "计算机科学",
        "years_of_experience": 2, "skills": ["Python", "python"],
        "projects": [{"name": "图像分类", "description": "ResNet", "skills_used": ["PyTorch"]}],
        "raw_text": "模型乱填的内容",
    }
    monkeypatch.setattr(resume_parser, "call_llm_json", lambda s, u: fake)
    resume = parse_resume(sample_txt)
    assert isinstance(resume, Resume)
    assert resume.name == "张三"
    assert resume.skills == ["Python"]  # 词典标准名+去重
    assert resume.raw_text == "张三，本科，熟悉 Python。"  # 回填原文而非模型输出


def test_parse_resume_missing_fields(sample_txt: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM 输出缺字段：用默认值填充，不崩溃"""
    monkeypatch.setattr(resume_parser, "call_llm_json", lambda s, u: {"name": "李四"})
    resume = parse_resume(sample_txt)
    assert resume.name == "李四"
    assert resume.education == ""
    assert resume.skills == []
    assert resume.years_of_experience == 0


def test_parse_resume_llm_failure(sample_txt: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM 调用失败：返回空 Resume（不是 None），保留原文"""

    def raise_error(s: str, u: str) -> dict[str, Any]:
        raise RuntimeError("模拟调用失败")

    monkeypatch.setattr(resume_parser, "call_llm_json", raise_error)
    resume = parse_resume(sample_txt)
    assert isinstance(resume, Resume)
    assert resume.name == ""
    assert resume.raw_text == "张三，本科，熟悉 Python。"


def test_parse_resume_retry_then_success(sample_txt: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """第一次解析异常，重试后成功（校验失败重试机制）"""
    calls: list[int] = []

    def flaky(s: str, u: str) -> dict[str, Any]:
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("模拟第一次输出非法")
        return {"name": "王五"}

    monkeypatch.setattr(resume_parser, "call_llm_json", flaky)
    resume = parse_resume(sample_txt)
    assert resume.name == "王五"
    assert len(calls) == 2