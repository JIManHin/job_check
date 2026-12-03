# -*- coding: utf-8 -*-
"""comparator.py 的单元测试：排序、Top缺口提取、对比报告内容"""
from typing import Any

from comparator import JobComparison, compare_jobs
from report import build_comparison_markdown
from schemas import Job, Resume


def make_resume(**overrides: Any) -> Resume:
    """构造基准简历"""
    data: dict[str, Any] = {
        "name": "张三", "education": "本科", "major": "计算机科学",
        "years_of_experience": 1, "skills": ["Python"], "projects": [], "raw_text": "测试",
    }
    data.update(overrides)
    return Resume(**data)


def make_job(job_id: str, required: list[str], preferred: list[str] | None = None, **overrides: Any) -> Job:
    """构造岗位"""
    data: dict[str, Any] = {
        "job_id": job_id, "title": f"岗位{job_id}", "company_type": "大厂",
        "required_skills": required, "preferred_skills": preferred or [],
        "min_education": "本科", "min_experience": 1, "description": "测试",
    }
    data.update(overrides)
    return Job(**data)


def test_sorted_desc() -> None:
    """结果按总分降序：全命中 > 半命中 > 零命中"""
    jobs = [make_job("B", ["Python", "SQL"]), make_job("C", ["SQL"]), make_job("A", ["Python"])]
    comps = compare_jobs(make_resume(), jobs)
    assert [c.job_title for c in comps] == ["岗位A", "岗位B", "岗位C"]
    assert [c.total_score for c in comps] == [100, 75, 50]
    assert all(isinstance(c, JobComparison) for c in comps)


def test_top_gaps_red_first_then_yellow() -> None:
    """Top3 缺口：红色优先，黄色补足，排除学历/经验"""
    job = make_job("X", ["Python", "LangChain", "Docker"], ["RAG", "SQL"], min_experience=2)
    resume = make_resume(education="大专", years_of_experience=0)
    comp = compare_jobs(resume, [job])[0]
    assert comp.top_gaps == ["LangChain", "Docker", "RAG"]
    assert "学历" not in comp.top_gaps and "经验" not in comp.top_gaps


def test_perfect_match_no_gaps() -> None:
    """全命中岗位无缺口"""
    job = make_job("P", ["Python"])
    comp = compare_jobs(make_resume(), [job])[0]
    assert comp.top_gaps == []
    assert comp.total_score == 100


def test_empty_jobs() -> None:
    """空岗位列表返回空结果"""
    assert compare_jobs(make_resume(), []) == []


def test_comparison_markdown() -> None:
    """对比报告含排名表/缺口详情/推荐结论；空列表不崩溃"""
    jobs = [make_job("A", ["Python"]), make_job("B", ["Python", "SQL"])]
    comps = compare_jobs(make_resume(), jobs)
    md = build_comparison_markdown(comps)
    assert "# 岗位对比分析报告" in md
    assert "**对比岗位数**：2" in md
    assert "| 1 | 岗位A | 大厂 | 100 |" in md
    assert "## 💡 推荐结论" in md
    assert "**最匹配岗位**：岗位A - 大厂（100分）" in md
    assert build_comparison_markdown([])  # 空列表也能生成头部