# -*- coding: utf-8 -*-
"""matcher.py 的单元测试：验证三维加权评分、边界情况与可解释性输出"""
from typing import Any

import pytest

from matcher import calculate_match
from schemas import Job, MatchResult, Resume


def make_resume(**overrides: Any) -> Resume:
    """构造基准简历：与基准岗位完全匹配（应得 100 分）"""
    data: dict[str, Any] = {
        "name": "张三",
        "education": "本科",
        "major": "计算机科学",
        "years_of_experience": 1,
        "skills": ["Python", "SQL", "Docker"],
        "projects": [],
        "raw_text": "测试简历",
    }
    data.update(overrides)
    return Resume(**data)


def make_job(**overrides: Any) -> Job:
    """构造基准岗位"""
    data: dict[str, Any] = {
        "job_id": "test_001",
        "title": "测试工程师",
        "company_type": "大厂",
        "required_skills": ["Python", "SQL"],
        "preferred_skills": ["Docker"],
        "min_education": "本科",
        "min_experience": 1,
        "description": "测试岗位",
    }
    data.update(overrides)
    return Job(**data)


def test_perfect_match() -> None:
    """完全匹配应得 100 分，且无缺失、无风险提示"""
    result = calculate_match(make_resume(), make_job())
    assert result.match_score == 100
    assert result.missing_required == []
    assert result.missing_preferred == []
    assert result.risk_flags == []


def test_skill_normalization() -> None:
    """技能比对应忽略大小写和首尾空格"""
    result = calculate_match(make_resume(skills=[" python ", "sql", "DOCKER"]), make_job())
    assert result.match_score == 100
    # 命中列表保留岗位 JD 的原始写法
    assert result.matched_skills == ["Python", "SQL"]


def test_empty_required_skills() -> None:
    """岗位核心技能为空：技能分给满分，避免除零"""
    result = calculate_match(make_resume(), make_job(required_skills=[]))
    assert result.match_score == 100
    assert "满分" in result.details["skill_detail"]


def test_empty_resume_skills() -> None:
    """简历技能为空：技能分 0，总分 = 0×0.5 + 100×0.3 + 100×0.2 = 50"""
    result = calculate_match(make_resume(skills=[]), make_job())
    assert result.match_score == 50
    assert result.missing_required == ["Python", "SQL"]


def test_partial_skill_match() -> None:
    """命中 1/2 核心技能：技能分 50，总分 = 25 + 30 + 20 = 75"""
    result = calculate_match(make_resume(skills=["Python"]), make_job())
    assert result.match_score == 75
    assert result.matched_skills == ["Python"]
    assert result.missing_required == ["SQL"]
    assert "1/2" in result.details["skill_detail"]


def test_missing_preferred() -> None:
    """未命中的偏好技能应进入 missing_preferred，不影响技能分"""
    result = calculate_match(make_resume(skills=["Python", "SQL"]), make_job())
    assert result.match_score == 100
    assert result.missing_preferred == ["Docker"]


@pytest.mark.parametrize(
    "resume_edu,job_edu,expected_total",
    [
        ("本科", "硕士", 88),   # 低一级：学历分 60 → 50 + 18 + 20
        ("大专", "硕士", 79),   # 低两级：学历分 30 → 50 + 9 + 20
        ("高中", "本科", 79),   # 未知学历按 0 级，低两级以上 → 30
        ("硕士", "本科", 100),  # 高于要求：满分
    ],
)
def test_education_tiers(resume_edu: str, job_edu: str, expected_total: int) -> None:
    """学历分档：满足=100，低一级=60，低两级及以上=30"""
    result = calculate_match(make_resume(education=resume_edu), make_job(min_education=job_edu))
    assert result.match_score == expected_total


@pytest.mark.parametrize(
    "years,expected_total",
    [
        (2, 100),    # 超出要求：100
        (0.5, 96),   # 差 0.5 年（1 年以内）：80 → 50 + 30 + 16
        (0, 96),     # 差 1 年（边界）：80
        (-1, 92),    # 差 2 年（边界）：60 → 50 + 30 + 12
        (-2, 88),    # 差 3 年：40 → 50 + 30 + 8
    ],
)
def test_experience_tiers(years: float, expected_total: int) -> None:
    """经验分档：满足=100，差1年内=80，差2年内=60，否则=40"""
    result = calculate_match(make_resume(years_of_experience=years), make_job())
    assert result.match_score == expected_total


def test_risk_flags() -> None:
    """学历和经验都不满足时，应给出两条硬条件提示（不淘汰）"""
    result = calculate_match(
        make_resume(education="大专", years_of_experience=0),
        make_job(min_education="本科", min_experience=2),
    )
    assert len(result.risk_flags) == 2
    assert any("学历" in flag for flag in result.risk_flags)
    assert any("经验" in flag for flag in result.risk_flags)


def test_details_present() -> None:
    """details 必须包含三个维度的计算过程说明（可解释性要求）"""
    result = calculate_match(make_resume(), make_job())
    assert isinstance(result, MatchResult)
    for key in ("skill_detail", "edu_detail", "exp_detail"):
        assert key in result.details
        assert result.details[key]  # 非空字符串


def test_score_range_and_type() -> None:
    """总分必须是 int 且在 0~100 之间"""
    result = calculate_match(
        make_resume(skills=[], education="高中", years_of_experience=-10),
        make_job(min_education="博士", min_experience=10),
    )
    assert isinstance(result.match_score, int)
    assert 0 <= result.match_score <= 100