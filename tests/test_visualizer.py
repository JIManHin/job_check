# -*- coding: utf-8 -*-
"""visualizer.py 的单元测试：图表结构、维度分数推断与配色（不做真实渲染）"""
from typing import Any

import plotly.graph_objects as go

from gap_analyzer import analyze_gap
from matcher import calculate_match
from schemas import Job, Resume
from visualizer import create_radar_chart, create_score_gauge, create_skill_bar_chart


def make_resume(**overrides: Any) -> Resume:
    """构造基准简历"""
    data: dict[str, Any] = {
        "name": "张三", "education": "本科", "major": "计算机科学",
        "years_of_experience": 1, "skills": ["Python"], "projects": [], "raw_text": "测试",
    }
    data.update(overrides)
    return Resume(**data)


def make_job(**overrides: Any) -> Job:
    """构造基准岗位：2 个必需技能"""
    data: dict[str, Any] = {
        "job_id": "t1", "title": "测试岗位", "company_type": "大厂",
        "required_skills": ["Python", "SQL"], "preferred_skills": ["Docker"],
        "min_education": "本科", "min_experience": 1, "description": "测试",
    }
    data.update(overrides)
    return Job(**data)


def test_radar_structure_and_scores() -> None:
    """雷达图：4 维闭合 5 点、技能=命中率、学历/经验按 risk_flags 推断"""
    resume = make_resume(education="大专", years_of_experience=0)
    job = make_job(min_experience=2)
    result = calculate_match(resume, job)
    fig = create_radar_chart(result, job)
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 2  # 能力区域 + 岗位要求参考线
    ability = fig.data[0]
    assert len(ability.r) == 5 and ability.r[0] == ability.r[-1]  # 首尾闭合
    assert ability.r[0] == 50   # 技能命中 1/2
    assert ability.r[1] == 60   # 学历不满足 → 60
    assert ability.r[2] == 60   # 经验不足 → 60
    assert ability.r[3] == 80   # 项目固定参考值
    assert fig.layout.width == 500 and fig.layout.height == 400
    assert fig.layout.title.text == "能力匹配雷达图"
    assert list(fig.data[1].r) == [100] * 5  # 满分参考线


def test_radar_no_risk_and_empty_required() -> None:
    """无风险时学历/经验=100；岗位无必需技能时技能=100"""
    resume = make_resume(skills=["Python", "SQL"])
    job = make_job(required_skills=[])
    fig = create_radar_chart(calculate_match(resume, job), job)
    assert list(fig.data[0].r)[:4] == [100, 100, 100, 80]


def test_gauge_value_and_size() -> None:
    """仪表盘：数值正确、尺寸 300x250、三段色阶"""
    fig = create_score_gauge(70)
    assert isinstance(fig, go.Figure)
    assert fig.data[0].value == 70
    assert fig.layout.width == 300 and fig.layout.height == 250
    assert len(fig.data[0].gauge.steps) == 3
    assert fig.data[0].title.text == "匹配度"


def test_skill_bar_levels_and_filter() -> None:
    """柱状图：优先级映射正确、颜色按 level、排除学历/经验项"""
    resume = make_resume(education="大专", years_of_experience=0)
    job = make_job(min_experience=2)
    result = calculate_match(resume, job)
    report = analyze_gap(resume, job, result)
    fig = create_skill_bar_chart(report)
    assert isinstance(fig, go.Figure)
    skills = list(fig.data[0].x)
    assert "学历" not in skills and "经验" not in skills
    # Python 命中→绿(1)，SQL 缺必需→红(3)，Docker 缺偏好→黄(2)
    mapping = dict(zip(skills, fig.data[0].y))
    assert mapping["Python"] == 1
    assert mapping["SQL"] == 3
    assert mapping["Docker"] == 2
    colors = dict(zip(skills, fig.data[0].marker.color))
    assert colors["SQL"] == "#e5484d"
    assert colors["Docker"] == "#f5a623"
    assert colors["Python"] == "#30a46c"
    assert fig.layout.title.text == "技能缺口分析"