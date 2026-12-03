# -*- coding: utf-8 -*-
"""visualizer.py：可视化模块（plotly 交互式图表，供 app.py 调用）

在 app.py 中这样调用：
from visualizer import create_radar_chart, create_score_gauge, create_skill_bar_chart
fig = create_radar_chart(match_result, job)
st.plotly_chart(fig, width="stretch")   # streamlit 1.67+ 写法
"""
import json
from pathlib import Path

import plotly.graph_objects as go

from gap_analyzer import analyze_gap
from matcher import calculate_match
from schemas import GapReport, Job, MatchResult, Resume

# 中文字体：优先微软雅黑，回退黑体，保证 Windows 下中文正常显示
_FONT_FAMILY = "Microsoft YaHei, SimHei, sans-serif"
# 专业配色（与 app.py 卡片一致）：红/黄/绿 + 主题蓝
_COLOR_RED = "#e5484d"
_COLOR_YELLOW = "#f5a623"
_COLOR_GREEN = "#30a46c"
_COLOR_BLUE = "rgb(31, 119, 255)"
_LEVEL_PRIORITY = {"critical": 3, "partial": 2, "ready": 1}
_LEVEL_COLOR = {"critical": _COLOR_RED, "partial": _COLOR_YELLOW, "ready": _COLOR_GREEN}


def create_radar_chart(match_result: MatchResult, job: Job) -> go.Figure:
    """能力匹配雷达图：技能/学历/经验/项目 四维 + 岗位要求满分参考线。

    维度分数来源（MatchResult 无独立数值字段，按约定推断）：
    - 技能：命中数 / 岗位要求数 × 100（岗位未列技能时给满分）
    - 学历：risk_flags 含"学历不满足"→ 60，否则 100
    - 经验：risk_flags 含"经验不足"→ 60，否则 100
    - 项目：暂无评分字段，固定参考值 80
    """
    if not job.required_skills:
        skill_score = 100.0
    else:
        skill_score = len(match_result.matched_skills) / len(job.required_skills) * 100
    edu_score = 60.0 if any("学历不满足" in f for f in match_result.risk_flags) else 100.0
    exp_score = 60.0 if any("经验不足" in f for f in match_result.risk_flags) else 100.0
    project_score = 80.0  # 项目匹配度：暂用固定参考值

    categories = ["技能匹配", "学历匹配", "经验匹配", "项目匹配"]
    values = [skill_score, edu_score, exp_score, project_score]
    # 闭合雷达图：类目和数值都要首尾相接（修正示例中只闭合数值的错位问题）
    closed_categories = categories + categories[:1]
    closed_values = values + values[:1]

    fig = go.Figure()
    # 你的能力：蓝色半透明填充区域，悬停显示具体分数
    fig.add_trace(go.Scatterpolar(
        r=closed_values, theta=closed_categories, fill="toself", name="你的能力",
        line=dict(color=_COLOR_BLUE), fillcolor="rgba(31, 119, 255, 0.3)",
        hovertemplate="%{theta}：%{r:.0f} 分<extra>你的能力</extra>",
    ))
    # 岗位要求参考线：灰色虚线满分环
    fig.add_trace(go.Scatterpolar(
        r=[100] * len(closed_categories), theta=closed_categories, mode="lines",
        name="岗位要求", line=dict(color="gray", dash="dash"), hoverinfo="skip",
    ))
    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 100], tickfont=dict(size=10),
                            showline=False, gridcolor="#e8ecf3"),
            angularaxis=dict(tickfont=dict(size=14), gridcolor="#e8ecf3"),
        ),
        title=dict(text="能力匹配雷达图", font=dict(size=16)),
        showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=-0.2),
        width=500, height=400, margin=dict(l=50, r=50, t=50, b=50),
        font=dict(family=_FONT_FAMILY, size=14),
    )
    return fig


def create_score_gauge(score: int) -> go.Figure:
    """匹配度仪表盘：<60 红 / 60-79 橙 / ≥80 绿，指针+数字直观展示总分"""
    bar_color = _COLOR_GREEN if score >= 80 else (_COLOR_YELLOW if score >= 60 else _COLOR_RED)
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=score,
        title={"text": "匹配度", "font": {"size": 16}},
        number={"font": {"size": 36, "color": bar_color}},
        gauge={
            "axis": {"range": [0, 100], "tickfont": {"size": 10}},
            "bar": {"color": bar_color, "thickness": 0.25},
            "bgcolor": "white", "borderwidth": 0,
            # 三段浅色底：红区 0-60 / 橙区 60-80 / 绿区 80-100
            "steps": [
                {"range": [0, 60], "color": "#fde8e8"},
                {"range": [60, 80], "color": "#fdf3e0"},
                {"range": [80, 100], "color": "#e6f6ee"},
            ],
            "threshold": {"line": {"color": bar_color, "width": 3}, "thickness": 0.8, "value": score},
        },
    ))
    fig.update_layout(
        width=300, height=250, margin=dict(l=30, r=30, t=50, b=20),
        font=dict(family=_FONT_FAMILY, size=14),
    )
    return fig


def create_skill_bar_chart(gap_report: GapReport) -> go.Figure:
    """技能缺口柱状图：X=技能名，Y=优先级（红=3 黄=2 绿=1），颜色按 level。

    学历/经验属于硬条件而非技能，不进入本图。
    """
    gaps = [g for g in gap_report.gaps if g.skill not in ("学历", "经验")]
    fig = go.Figure(go.Bar(
        x=[g.skill for g in gaps],
        y=[_LEVEL_PRIORITY[g.level] for g in gaps],
        marker_color=[_LEVEL_COLOR[g.level] for g in gaps],
        hovertemplate="%{x}<br>优先级：%{y}<extra></extra>",
    ))
    fig.update_layout(
        title=dict(text="技能缺口分析", font=dict(size=16)),
        xaxis=dict(title="技能", tickangle=-30),
        yaxis=dict(title="优先级", tickvals=[1, 2, 3],
                   ticktext=["绿·已具备", "黄·建议补", "红·必须补"], range=[0, 3.5]),
        width=600, height=400, margin=dict(l=60, r=30, t=50, b=80),
        plot_bgcolor="white", font=dict(family=_FONT_FAMILY, size=14),
    )
    if not gaps:
        # 无技能差距时给出友好占位提示
        fig.add_annotation(text="暂无技能差距数据", showarrow=False, font=dict(size=14))
    return fig


if __name__ == "__main__":
    # 测试块：真实数据链路 → 三个图表在浏览器中预览
    jobs_path = Path(__file__).parent / "data" / "jobs.json"
    with open(jobs_path, encoding="utf-8") as f:
        first_job = Job(**json.load(f)[0])

    test_resume = Resume(
        name="张三", education="本科", major="计算机科学", years_of_experience=1,
        skills=["Python", "Git", "Docker"], projects=[], raw_text="测试简历",
    )
    result = calculate_match(test_resume, first_job)
    report = analyze_gap(test_resume, first_job, result)

    radar = create_radar_chart(result, first_job)
    gauge = create_score_gauge(result.match_score)
    bar = create_skill_bar_chart(report)
    print("三个图表构造成功，正在浏览器中打开预览...")
    radar.show()
    gauge.show()
    bar.show()