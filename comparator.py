# -*- coding: utf-8 -*-
"""comparator.py：多岗位对比（2-5 个岗位按匹配度排名，从"单岗位体检"升级为"岗位推荐"）"""
from dataclasses import dataclass

from gap_analyzer import analyze_gap
from matcher import calculate_match
# 复用 report 的维度分推导，保证对比页/单岗位页/报告三处口径一致
from report import _dimension_scores
from schemas import GapReport, Job, Resume


@dataclass
class JobComparison:
    """单个岗位的对比结果"""
    job_title: str
    company: str          # 公司类型（Job 模型无公司名字段，用 company_type）
    total_score: float
    skill_score: float
    edu_score: float
    exp_score: float
    top_gaps: list[str]   # Top 3 缺口技能名（红色优先，黄色补足）
    gap_report: GapReport  # 完整差距报告，供展开查看与下载


def compare_jobs(resume: Resume, jobs: list[Job]) -> list[JobComparison]:
    """对多个岗位进行匹配度对比，按总分降序返回。

    说明：技能归一化已内置于 matcher（utils 词典），无需外部传 skill_dict。
    """
    results: list[JobComparison] = []
    for job in jobs:
        match_result = calculate_match(resume, job)
        gap_report = analyze_gap(resume, job, match_result)
        scores = _dimension_scores(resume, job, match_result)

        # Top 3 缺口：先取红色（缺硬性要求），不足 3 个用黄色（加分项）补；
        # 学历/经验属于硬条件而非技能，不进入技能缺口榜
        red = [g.skill for g in gap_report.gaps
               if g.level == "critical" and g.skill not in ("学历", "经验")]
        yellow = [g.skill for g in gap_report.gaps
                  if g.level == "partial" and g.skill not in ("学历", "经验")]
        top_gaps = (red + yellow)[:3]

        results.append(JobComparison(
            job_title=job.title,
            # 公司名优先用真实公司（爬虫字段），为空降级用公司类型（手工岗位）
            company=job.company or job.company_type,
            total_score=float(match_result.match_score),
            skill_score=scores["技能匹配"],
            edu_score=scores["学历匹配"],
            exp_score=scores["经验匹配"],
            top_gaps=top_gaps,
            gap_report=gap_report,
        ))

    # 按总分降序排列（最匹配的排最前）
    results.sort(key=lambda c: c.total_score, reverse=True)
    return results