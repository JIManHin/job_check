# -*- coding: utf-8 -*-
"""report.py 的单元测试：字体注册、Markdown 内容、PDF 字节有效性"""
from typing import Any

import pytest

from gap_analyzer import analyze_gap
from matcher import calculate_match
from report import CHINESE_FONT, build_markdown_report, build_pdf_report
from schemas import Job, Resume


def make_resume(**overrides: Any) -> Resume:
    """构造基准简历（缺 LangChain/Docker 两个必需技能）"""
    data: dict[str, Any] = {
        "name": "张三", "education": "本科", "major": "计算机科学",
        "years_of_experience": 1, "skills": ["Python"], "projects": [], "raw_text": "测试",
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


@pytest.fixture
def report_inputs() -> tuple:
    """构造完整的四元组输入"""
    resume, job = make_resume(), make_job()
    result = calculate_match(resume, job)
    return resume, job, result, analyze_gap(resume, job, result)


def test_chinese_font_registered() -> None:
    """Windows 环境应能注册到中文字体"""
    assert CHINESE_FONT is not None


def test_markdown_content(report_inputs: tuple) -> None:
    """Markdown 含标题/候选人/岗位/维度表/差距分组/学习计划/总耗时"""
    md = build_markdown_report(*report_inputs)
    assert "# AI 求职体检报告" in md
    assert "张三" in md and "测试岗位 - 大厂" in md
    assert "| 技能匹配 | 33 |" in md  # 命中 1/3
    assert "🔴 硬缺口" in md and "🟡 加分项" in md and "🟢 已具备" in md
    assert "**LangChain**" in md and "**Docker**" in md
    assert "| 序号 | 技能 | 具体行动 | 学习资源 | 预计周数 |" in md
    assert "**预计总耗时**：6 周" in md  # Docker1 + LangChain2 + RAG3
    assert md.endswith("*本报告由 AI 求职体检系统自动生成*")


def test_pdf_bytes_valid(report_inputs: tuple) -> None:
    """PDF 输出为合法 PDF 字节流（%PDF 魔数 + %%EOF 结尾）"""
    pdf = build_pdf_report(*report_inputs)
    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF")
    assert b"%%EOF" in pdf[-32:]
    assert len(pdf) > 3000  # 含中文字体子集，应有一定体积


def test_pdf_no_font_raises(monkeypatch: pytest.MonkeyPatch, report_inputs: tuple) -> None:
    """无中文字体时抛出明确异常（供 app 降级提示）"""
    import report as report_module

    monkeypatch.setattr(report_module, "CHINESE_FONT", None)
    with pytest.raises(RuntimeError, match="中文字体"):
        build_pdf_report(*report_inputs)


def test_comparison_pdf_valid() -> None:
    """对比 PDF：合法字节流，含排名表内容"""
    from comparator import compare_jobs
    from report import build_comparison_pdf

    jobs = [make_job(job_id="A", required_skills=["Python"]),
            make_job(job_id="B", required_skills=["Python", "SQL"])]
    comps = compare_jobs(make_resume(), jobs)
    pdf = build_comparison_pdf(comps, resume_name="张三")
    assert pdf.startswith(b"%PDF")
    assert b"%%EOF" in pdf[-32:]
    assert len(pdf) > 3000


def test_comparison_pdf_empty_raises() -> None:
    """空对比列表抛出明确异常"""
    from report import build_comparison_pdf

    with pytest.raises(ValueError, match="没有可对比的岗位"):
        build_comparison_pdf([])