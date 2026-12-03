# -*- coding: utf-8 -*-
"""schemas.py 的单元测试：验证各 Pydantic 模型的构造、默认值与校验行为"""
from typing import Any

import pytest
from pydantic import ValidationError

from schemas import (
    GapItem,
    GapReport,
    Job,
    MatchResult,
    Project,
    Resume,
    RoadmapItem,
)


@pytest.fixture
def project_data() -> dict[str, Any]:
    """一个合法的项目字典"""
    return {
        "name": "图像分类项目",
        "description": "使用 PyTorch 训练 ResNet 做图像分类",
        "skills_used": ["Python", "PyTorch"],
    }


@pytest.fixture
def resume_data(project_data: dict[str, Any]) -> dict[str, Any]:
    """一份合法的简历字典"""
    return {
        "name": "张三",
        "education": "本科",
        "major": "计算机科学",
        "skills": ["Python", "PyTorch"],
        "projects": [project_data],
        "raw_text": "张三，熟悉 Python 和 PyTorch，做过图像分类项目。",
    }


@pytest.fixture
def job_data() -> dict[str, Any]:
    """一个合法的岗位字典"""
    return {
        "job_id": "job_001",
        "title": "算法工程师",
        "company_type": "大厂",
        "required_skills": ["Python", "深度学习"],
        "preferred_skills": ["TensorFlow"],
        "min_education": "本科",
        "description": "负责推荐系统算法研发",
    }


def test_project_valid(project_data: dict[str, Any]) -> None:
    """Project 正常构造"""
    project = Project(**project_data)
    assert project.name == "图像分类项目"
    assert project.skills_used == ["Python", "PyTorch"]


def test_resume_valid_and_defaults(resume_data: dict[str, Any]) -> None:
    """Resume 正常构造，years_of_experience 默认为 0"""
    resume = Resume(**resume_data)
    assert resume.years_of_experience == 0.0
    # 嵌套字典应被自动解析为 Project 对象
    assert isinstance(resume.projects[0], Project)


def test_resume_experience_coercion(resume_data: dict[str, Any]) -> None:
    """years_of_experience 传 int 应被转成 float"""
    resume = Resume(**resume_data, years_of_experience=2)
    assert resume.years_of_experience == 2.0
    assert isinstance(resume.years_of_experience, float)


def test_resume_missing_required_field(resume_data: dict[str, Any]) -> None:
    """缺少必填字段 raw_text 应抛出 ValidationError"""
    del resume_data["raw_text"]
    with pytest.raises(ValidationError):
        Resume(**resume_data)


def test_job_valid_and_defaults(job_data: dict[str, Any]) -> None:
    """Job 正常构造，min_experience 默认为 0"""
    job = Job(**job_data)
    assert job.min_experience == 0.0
    assert job.required_skills == ["Python", "深度学习"]


def test_job_missing_required_field(job_data: dict[str, Any]) -> None:
    """缺少必填字段 title 应抛出 ValidationError"""
    del job_data["title"]
    with pytest.raises(ValidationError):
        Job(**job_data)


def test_match_result_valid() -> None:
    """MatchResult 正常构造"""
    result = MatchResult(
        match_score=80,
        matched_skills=["Python"],
        missing_required=["深度学习"],
        missing_preferred=["TensorFlow"],
        risk_flags=[],
    )
    assert result.match_score == 80
    assert result.missing_required == ["深度学习"]


def test_match_result_invalid_score_type() -> None:
    """match_score 传非数字字符串应抛出 ValidationError"""
    with pytest.raises(ValidationError):
        MatchResult(
            match_score="高",
            matched_skills=[],
            missing_required=[],
            missing_preferred=[],
            risk_flags=[],
        )


@pytest.mark.parametrize("level", ["critical", "partial", "ready"])
def test_gap_item_valid_levels(level: str) -> None:
    """GapItem.level 三个合法枚举值均可通过"""
    item = GapItem(skill="TensorFlow", level=level, reason="测试原因")
    assert item.level == level


def test_gap_item_invalid_level() -> None:
    """GapItem.level 非法值应抛出 ValidationError"""
    with pytest.raises(ValidationError):
        GapItem(skill="TensorFlow", level="unknown", reason="测试原因")


def test_roadmap_item_valid() -> None:
    """RoadmapItem 正常构造（T5 改名：action/resource）"""
    item = RoadmapItem(
        skill="TensorFlow",
        action="完成一个入门级实战项目",
        resource="官方文档 + 在线课程",
        weeks=2,
    )
    assert item.weeks == 2
    assert item.action and item.resource


def test_gap_report_nested(resume_data: dict[str, Any]) -> None:
    """GapReport 嵌套 GapItem / RoadmapItem 应被正确解析"""
    report = GapReport(
        resume_name="张三",
        job_title="算法工程师",
        match_score=80,
        gaps=[{"skill": "TensorFlow", "level": "partial", "reason": "未提及"}],
        learning_plan=[
            {
                "skill": "TensorFlow",
                "action": "完成一个入门级实战项目",
                "resource": "官方文档",
                "weeks": 2,
            }
        ],
    )
    assert isinstance(report.gaps[0], GapItem)
    assert isinstance(report.learning_plan[0], RoadmapItem)
    assert report.summary == ""  # summary 默认空串


def test_gap_report_invalid_nested_level() -> None:
    """GapReport 内嵌 GapItem 的非法 level 也应被拦截"""
    with pytest.raises(ValidationError):
        GapReport(
            resume_name="张三",
            job_title="算法工程师",
            match_score=80,
            gaps=[{"skill": "TensorFlow", "level": "bad", "reason": "未提及"}],
            learning_plan=[],
        )