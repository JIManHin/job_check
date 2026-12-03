# -*- coding: utf-8 -*-
"""semantic_matcher.py 的单元测试：JSON 提取容错、失败降级（全部 mock，不真实调 API）"""
from typing import Any

import pytest

import semantic_matcher
from industry_config import get_industry
from schemas import Job, Resume
from semantic_matcher import extract_json, semantic_match


def make_resume() -> Resume:
    """构造测试简历"""
    return Resume(name="张三", education="本科", major="法学", years_of_experience=1,
                  skills=["合同审查"], projects=[], raw_text="测试")


def make_job() -> Job:
    """构造测试岗位"""
    return Job(job_id="t1", title="执业律师", company_type="未知",
               required_skills=["法律职业资格", "合同审查"], preferred_skills=[],
               min_education="硕士", min_experience=1, description="诉讼与非诉业务")


def test_extract_json_pure() -> None:
    """纯 JSON 直接解析"""
    assert extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_markdown() -> None:
    """markdown 代码块包裹的 JSON"""
    text = '前置说明\n```json\n{"skill_score": 80}\n```\n后置说明'
    assert extract_json(text) == {"skill_score": 80}


def test_extract_json_embedded() -> None:
    """混杂文本中截取首尾花括号"""
    assert extract_json('好的，结果如下 {"a": 2} 以上') == {"a": 2}


def test_extract_json_invalid_raises() -> None:
    """非法输入抛 ValueError"""
    with pytest.raises(ValueError):
        extract_json("完全不是 JSON")


def test_semantic_match_failure_returns_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM 调用失败时静默降级返回 None"""

    def raise_error(system: str, user: str) -> dict:
        raise RuntimeError("模拟 API 失败")

    monkeypatch.setattr(semantic_matcher, "call_llm_json", raise_error)
    assert semantic_match(make_resume(), make_job(), get_industry("法律")) is None


def test_semantic_match_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM 返回合法结果：经 Pydantic 校验后返回完整结构"""
    fake: dict[str, Any] = {
        "matched_skills": [{"candidate_skill": "合同审查", "job_requirement": "合同审查",
                            "relevance": 1.0, "reason": "完全一致"}],
        "missing_skills": [{"requirement": "法律职业资格", "importance": "high",
                            "reason": "执业前提", "learning_path": "备考法考"}],
        "certification_check": {"required": ["法律职业资格证"], "held": [],
                                "missing": ["法律职业资格证"], "is_blocking": True},
        "skill_score": 50,
        "overall_comment": "技能部分匹配，缺执业证书",
    }
    monkeypatch.setattr(semantic_matcher, "call_llm_json", lambda s, u: fake)
    result = semantic_match(make_resume(), make_job(), get_industry("法律"))
    assert result is not None
    assert result["skill_score"] == 50
    assert result["certification_check"]["is_blocking"] is True
    assert result["partial_matched"] == []  # 缺字段补默认


def test_semantic_match_invalid_score_degrades(monkeypatch: pytest.MonkeyPatch) -> None:
    """分数越界（违反 Pydantic 约束）视为失败，降级 None"""
    monkeypatch.setattr(semantic_matcher, "call_llm_json", lambda s, u: {"skill_score": 150})
    assert semantic_match(make_resume(), make_job(), get_industry("法律")) is None


# ---------- 混合匹配与通用缺口分析 ----------
def test_match_hybrid_keyword_only() -> None:
    """use_llm=False：纯关键词 + 行业权重（销售 0.45/0.15/0.40）"""
    from matcher import match_hybrid
    from schemas import Job as JobModel

    resume = Resume(name="张三", education="本科", major="商科", years_of_experience=1,
                    skills=["Python"], projects=[], raw_text="t")
    job = JobModel(job_id="t", title="销售", company_type="未知",
                   required_skills=["Python", "SQL"], preferred_skills=[],
                   min_education="本科", min_experience=1, description="测试", industry="销售")
    result = match_hybrid(resume, job, industry_code="销售", use_llm=False)
    # 技能50×0.45 + 学历100×0.15 + 经验100×0.40 = 77.5 → 78
    assert result.match_score == 78
    assert result.skill_score == 50.0 and result.edu_score == 100.0
    assert result.industry == "销售" and result.semantic_result == {}


def test_match_hybrid_license_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """持证行业缺证：总分封顶 40 并追加风险提示"""
    from matcher import match_hybrid

    fake = {"skill_score": 90, "certification_check": {
        "required": ["法律职业资格证"], "held": [], "missing": ["法律职业资格证"], "is_blocking": True}}
    monkeypatch.setattr(semantic_matcher, "semantic_match", lambda r, j, i: fake)
    result = match_hybrid(make_resume(), make_job(), industry_code="法律", use_llm=True)
    assert result.match_score == 40
    assert any("持证上岗" in flag for flag in result.risk_flags)
    assert result.semantic_result["skill_score"] == 90


def test_match_hybrid_degrade(monkeypatch: pytest.MonkeyPatch) -> None:
    """语义失败：静默降级为关键词分 + 行业权重，不崩溃"""
    from matcher import match_hybrid

    monkeypatch.setattr(semantic_matcher, "semantic_match", lambda r, j, i: None)
    result = match_hybrid(make_resume(), make_job(), industry_code="法律", use_llm=True)
    assert result.semantic_result == {}
    # 关键词技能 50（合同审查命中1/2），法律权重 0.45/0.30/0.25，学历本科投硕士岗60
    assert result.skill_score == 50.0
    assert result.match_score == round(50 * 0.45 + 60 * 0.30 + 100 * 0.25)


def test_analyze_gap_universal_semantic() -> None:
    """语义结果驱动：证书红缺口置顶 + 24 周备考 + LLM 学习路径"""
    from gap_analyzer import analyze_gap_universal
    from matcher import match_hybrid
    from schemas import MatchResult

    result = match_hybrid(make_resume(), make_job(), industry_code="法律", use_llm=False)
    result.semantic_result = {
        "matched_skills": [{"candidate_skill": "合同审查", "job_requirement": "合同审查",
                            "relevance": 1.0, "reason": "一致"}],
        "missing_skills": [{"requirement": "诉讼实务", "importance": "medium",
                            "reason": "庭审经验不足", "learning_path": "模拟法庭训练"}],
        "certification_check": {"required": ["法律职业资格证"], "held": [],
                                "missing": ["法律职业资格证"], "is_blocking": True},
        "skill_score": 50, "overall_comment": "缺执业证书",
    }
    report = analyze_gap_universal(make_resume(), make_job(), result, industry_code="法律")
    assert report.gaps[0].skill == "法律职业资格证" and report.gaps[0].level == "critical"
    assert report.learning_plan[0].weeks == 24
    assert any(i.action == "模拟法庭训练" for i in report.learning_plan)
    assert "缺执业证书" in report.summary
    assert any(g.level == "ready" for g in report.gaps)


def test_analyze_gap_universal_degrade() -> None:
    """无语义结果：降级到原关键词分析，输出与原函数一致"""
    from gap_analyzer import analyze_gap, analyze_gap_universal
    from matcher import calculate_match

    resume, job = make_resume(), make_job()
    result = calculate_match(resume, job)
    assert analyze_gap_universal(resume, job, result) == analyze_gap(resume, job, result)