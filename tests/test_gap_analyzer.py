# -*- coding: utf-8 -*-
"""gap_analyzer.py 的单元测试：差距分级、建议生成、计划排序与摘要"""
from typing import Any

from gap_analyzer import analyze_gap, build_advice, classify_gap
from matcher import calculate_match
from schemas import GapReport, Job, Resume


def make_resume(**overrides: Any) -> Resume:
    """构造基准简历"""
    data: dict[str, Any] = {
        "name": "张三", "education": "本科", "major": "计算机科学",
        "years_of_experience": 1, "skills": ["Python"], "projects": [], "raw_text": "测试简历",
    }
    data.update(overrides)
    return Resume(**data)


def make_job(**overrides: Any) -> Job:
    """构造基准岗位"""
    data: dict[str, Any] = {
        "job_id": "t1", "title": "测试岗位", "company_type": "大厂",
        "required_skills": ["Python", "LangChain", "Docker"],
        "preferred_skills": ["RAG"], "min_education": "本科",
        "min_experience": 1, "description": "测试",
    }
    data.update(overrides)
    return Job(**data)


def test_classify_gap() -> None:
    """红/黄/绿分级，别名也能正确判定"""
    job = make_job(required_skills=["Python"], preferred_skills=["Docker"])
    assert classify_gap("py", job) == "critical"      # 别名→硬性要求
    assert classify_gap("docker", job) == "partial"   # 加分项
    assert classify_gap("SQL", job) == "ready"        # 无关技能视为已具备档


def test_build_advice_known_and_unknown() -> None:
    """知识库命中用专属建议；未命中用通用模板（2 周）"""
    docker = build_advice("docker")  # 小写别名也应命中 Docker 条目
    assert docker["weeks"] == 1
    assert "容器化" in docker["action"]
    generic = build_advice("Kubernetes")
    assert generic["weeks"] == 2
    assert "Kubernetes" in generic["action"]


def test_analyze_gap_levels_and_order() -> None:
    """分级正确；学习计划红色优先、同级按 weeks 升序"""
    resume, job = make_resume(), make_job()
    report = analyze_gap(resume, job, calculate_match(resume, job))
    assert isinstance(report, GapReport)
    levels = {g.skill: g.level for g in report.gaps}
    assert levels["LangChain"] == "critical"
    assert levels["Docker"] == "critical"
    assert levels["RAG"] == "partial"
    assert levels["Python"] == "ready"
    # Docker(1周) 排在 LangChain(2周) 前，黄色 RAG(3周) 最后
    assert [i.skill for i in report.learning_plan] == ["Docker", "LangChain", "RAG"]


def test_edu_exp_gaps() -> None:
    """学历/经验不足时生成对应差距项，但不进入技能学习计划"""
    resume = make_resume(education="大专", years_of_experience=0)
    job = make_job(required_skills=["Python"], preferred_skills=[], min_experience=2)
    report = analyze_gap(resume, job, calculate_match(resume, job))
    levels = {g.skill: g.level for g in report.gaps}
    assert levels["学历"] == "critical"
    assert levels["经验"] == "partial"
    assert report.learning_plan == []  # 技能全命中，无技能学习计划


def test_summary_rating_and_length() -> None:
    """摘要含匹配度评价，且不超过 200 字"""
    # 全命中 → 优秀
    perfect = make_resume(skills=["Python", "LangChain", "Docker", "RAG"])
    job = make_job()
    report = analyze_gap(perfect, job, calculate_match(perfect, job))
    assert "优秀" in report.summary
    assert "硬性要求已全部覆盖" in report.summary
    assert len(report.summary) <= 200
    # 严重不匹配 → 需重点提升
    weak = make_resume(skills=[], education="高中", years_of_experience=0)
    hard_job = make_job(min_education="博士", min_experience=5)
    report2 = analyze_gap(weak, hard_job, calculate_match(weak, hard_job))
    assert "需重点提升" in report2.summary
    assert len(report2.summary) <= 200


def test_summary_total_weeks() -> None:
    """摘要包含红色缺口总耗时：Docker1 + LangChain2 = 3 周"""
    resume, job = make_resume(), make_job()
    report = analyze_gap(resume, job, calculate_match(resume, job))
    assert "3周" in report.summary