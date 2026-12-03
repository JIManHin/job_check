# -*- coding: utf-8 -*-
"""gap_analyzer.py：差距分析与学习建议生成（纯规则 + 硬编码知识库，不调用 LLM）

把 matcher 算出的"缺什么"转成"怎么补"：
- 差距分级：🔴 critical（硬性要求缺失）/ 🟡 partial（加分项缺失）/ 🟢 ready（已具备）
- 学习建议：常见技能查 SKILL_ADVICE 知识库，其余用通用模板
- 学习计划排序：红色 > 黄色，同级按 weeks 升序（先做快的，快速见效）
- 学历/经验差距：用 match_result.risk_flags 判断（与 edu_score/exp_score<100 等价）
"""
import json
from pathlib import Path

from matcher import calculate_match
from schemas import GapItem, GapReport, Job, MatchResult, Resume, RoadmapItem
from utils import normalize_skill

# 技能建议知识库：key 必须是词典标准名（与 utils.normalize_skill 输出一致）
SKILL_ADVICE: dict[str, dict] = {
    "Python": {"action": "刷 50 道 LeetCode 简单/中等题，巩固基础语法", "resource": "LeetCode + 官方文档", "weeks": 2},
    "PyTorch": {"action": "复现一个经典模型（如 ResNet）并跑通训练流程", "resource": "PyTorch 官方教程 + GitHub 开源项目", "weeks": 3},
    "LangChain": {"action": "做一个能调用本地知识库的问答机器人", "resource": "LangChain 官方文档 + 实战博客", "weeks": 2},
    "RAG": {"action": "搭建一个基于向量检索的文档问答系统", "resource": "LangChain + Chroma/Milvus 教程", "weeks": 3},
    "LLM": {"action": "学习 Prompt Engineering 技巧，微调一个小模型", "resource": "HuggingFace 课程 + OpenAI Cookbook", "weeks": 4},
    "Docker": {"action": "把自己的项目容器化，写 Dockerfile 和 docker-compose", "resource": "Docker 官方入门教程", "weeks": 1},
    "SQL": {"action": "练习多表 JOIN、窗口函数，做一个数据分析小项目", "resource": "牛客网 SQL 题库", "weeks": 2},
    "Transformer": {"action": "手撸一个简化版 Transformer，理解 Attention 机制", "resource": "《The Illustrated Transformer》+ 源码", "weeks": 3},
}

# 三档差距的说明文案模板
_RED_REASON = "{skill} 是目标岗位的硬性要求，JD 中明确列出。当前简历完全没有体现，会直接影响简历筛选通过率。"
_YELLOW_REASON = "{skill} 是目标岗位的加分项。补上后能显著提升竞争力，尤其在候选人水平接近时是决定性因素。"
_GREEN_REASON = "{skill} 已具备，建议在简历中补充具体项目案例或量化成果，增强说服力。"
_EDU_REASON = "学历未达岗位要求。短期建议：在简历中突出项目经验和竞赛获奖来弥补；长期建议：考虑在职硕士或相关认证。"
_EXP_REASON = "经验年限不足。建议：把课程项目、实习、开源贡献都包装成项目经历，用量化成果体现能力。"


def _skill_key(skill: str) -> str:
    """比对 key：与 matcher 相同的标准化，保证别名也能正确分级"""
    return normalize_skill(skill).lower()


def classify_gap(skill: str, job: Job) -> str:
    """判断技能差距级别：硬性要求→critical，加分项→partial，其余→ready"""
    key = _skill_key(skill)
    if any(_skill_key(s) == key for s in job.required_skills):
        return "critical"
    if any(_skill_key(s) == key for s in job.preferred_skills):
        return "partial"
    return "ready"


def build_advice(skill: str) -> dict:
    """生成学习建议：知识库命中用专属建议，未命中用通用模板"""
    canonical = normalize_skill(skill)
    if canonical in SKILL_ADVICE:
        return dict(SKILL_ADVICE[canonical])  # 拷贝，避免调用方误改知识库
    return {
        "action": f"系统学习 {canonical} 的基础概念，完成一个入门级实战项目",
        "resource": "官方文档 + B站/慕课网入门课程",
        "weeks": 2,
    }


def _build_summary(match_result: MatchResult, red_plan: list[RoadmapItem], red_weeks: int) -> str:
    """生成 200 字以内的总结：评价 + 关键缺口 + 总耗时 + 鼓励"""
    score = match_result.match_score
    rating = "优秀" if score >= 80 else ("良好" if score >= 60 else "需重点提升")
    parts = [f"总体匹配度{score}分（{rating}）。"]
    if red_plan:
        key_names = "、".join(item.skill for item in red_plan[:2])
        parts.append(f"最关键的缺口是{key_names}，建议优先补齐。")
        fastest = "和".join(f"{item.skill}（{item.weeks}周）" for item in red_plan[:2])
        parts.append(f"补齐全部红色缺口预计需要{red_weeks}周，建议先完成{fastest}，快速建立信心。")
    else:
        parts.append("硬性要求已全部覆盖，保持优势、按建议打磨细节即可。")
    parts.append("按清单逐个击破，每一步都算数，心仪的岗位离你不远！")
    return "".join(parts)
def analyze_gap(resume: Resume, job: Job, match_result: MatchResult) -> GapReport:
    """主入口：Resume + Job + MatchResult → GapReport"""
    gaps: list[GapItem] = []
    # 排序条目：(优先级 0红/1黄, weeks, 学习计划项)
    plan_entries: list[tuple[int, int, RoadmapItem]] = []
    red_weeks = 0

    # 🔴 红色：缺失的硬性要求
    for skill in match_result.missing_required:
        advice = build_advice(skill)
        gaps.append(GapItem(skill=skill, level="critical", reason=_RED_REASON.format(skill=skill)))
        plan_entries.append((0, advice["weeks"], RoadmapItem(skill=skill, **advice)))
        red_weeks += advice["weeks"]

    # 🟡 黄色：缺失的加分项
    for skill in match_result.missing_preferred:
        advice = build_advice(skill)
        gaps.append(GapItem(skill=skill, level="partial", reason=_YELLOW_REASON.format(skill=skill)))
        plan_entries.append((1, advice["weeks"], RoadmapItem(skill=skill, **advice)))

    # 🟢 绿色：已命中的技能
    for skill in match_result.matched_skills:
        gaps.append(GapItem(skill=skill, level="ready", reason=_GREEN_REASON.format(skill=skill)))

    # 学历/经验差距：risk_flags 有对应标记 ⇔ 该维度得分 < 100（不改动 matcher）
    if any("学历" in flag for flag in match_result.risk_flags):
        gaps.append(GapItem(skill="学历", level="critical", reason=_EDU_REASON))
    if any("经验" in flag for flag in match_result.risk_flags):
        gaps.append(GapItem(skill="经验", level="partial", reason=_EXP_REASON))

    # 学习计划排序：红色 > 黄色；同级按 weeks 升序（先做快的）
    plan_entries.sort(key=lambda entry: (entry[0], entry[1]))
    learning_plan = [entry[2] for entry in plan_entries]
    red_plan = [entry[2] for entry in plan_entries if entry[0] == 0]

    return GapReport(
        resume_name=resume.name,
        job_title=job.title,
        match_score=match_result.match_score,
        gaps=gaps,
        learning_plan=learning_plan,
        summary=_build_summary(match_result, red_plan, red_weeks),
    )


def estimate_weeks(importance: str) -> int:
    """按缺口重要性预估学习周数"""
    return {"high": 8, "medium": 4, "low": 2}.get(importance, 4)


def analyze_gap_universal(resume: Resume, job: Job, match_result: MatchResult,
                          industry_code: str = "AI") -> GapReport:
    """全行业通用缺口分析：优先用 LLM 语义结果，无语义结果时降级到原关键词分析。

    分级映射：importance=high → critical（红），medium/low → partial（黄），
    语义命中 → ready（绿）；持证行业缺证插入最前并给 24 周备考计划。
    """
    from industry_config import get_industry

    industry = get_industry(industry_code)
    semantic = match_result.semantic_result
    if not semantic:
        # 降级：完全复用原有关键词缺口分析（不修改原函数）
        return analyze_gap(resume, job, match_result)

    gaps: list[GapItem] = []
    plan_entries: list[tuple[int, int, RoadmapItem]] = []

    # 证书缺口：持证行业为红色置顶，非持证行业证书为黄色加分项
    cert_check = semantic.get("certification_check", {})
    for cert_name in cert_check.get("missing", []):
        blocking = bool(cert_check.get("is_blocking"))
        reason = (f"{industry.display_name}行业持证上岗要求，缺失该证书无法入职" if blocking
                  else f"{industry.display_name}行业常见证书，补上后显著提升竞争力")
        level = "critical" if blocking else "partial"
        gaps.append(GapItem(skill=cert_name, level=level, reason=reason))
        plan_entries.append((0 if blocking else 1, 24,
                             RoadmapItem(skill=cert_name, action=f"备考{cert_name}",
                                         resource="官方报名网站 + 培训机构", weeks=24)))

    # 缺失技能：high→红，medium/low→黄；学习路径来自 LLM，资源优先行业配置
    for item in semantic.get("missing_skills", []):
        requirement = item.get("requirement", "")
        if not requirement:
            continue
        importance = item.get("importance", "medium")
        level = "critical" if importance == "high" else "partial"
        gaps.append(GapItem(skill=requirement, level=level, reason=item.get("reason", "")))
        weeks = estimate_weeks(importance)
        plan_entries.append((0 if level == "critical" else 1, weeks,
                             RoadmapItem(skill=requirement,
                                         action=item.get("learning_path") or f"系统学习 {requirement} 并完成入门实战",
                                         resource=industry.learning_resources.get(requirement, "官方文档 + 相关课程"),
                                         weeks=weeks)))

    # 部分匹配：黄色，给出深化建议
    for item in semantic.get("partial_matched", []):
        requirement = item.get("job_requirement", "")
        if not requirement:
            continue
        gaps.append(GapItem(skill=requirement, level="partial", reason=item.get("gap", "")))
        plan_entries.append((1, 2, RoadmapItem(
            skill=requirement,
            action=f"深化 {requirement}：{item.get('gap') or '补齐经验差距'}",
            resource=industry.learning_resources.get(requirement, "官方文档 + 相关课程"), weeks=2)))

    # 语义命中：绿色
    for item in semantic.get("matched_skills", []):
        skill = item.get("candidate_skill", "")
        if skill:
            gaps.append(GapItem(skill=skill, level="ready", reason=item.get("reason", "")))

    # 学历/经验硬条件提示沿用关键词层 risk_flags
    if any("学历" in flag for flag in match_result.risk_flags):
        gaps.append(GapItem(skill="学历", level="critical", reason=_EDU_REASON))
    if any("经验" in flag for flag in match_result.risk_flags):
        gaps.append(GapItem(skill="经验", level="partial", reason=_EXP_REASON))

    plan_entries.sort(key=lambda entry: (entry[0], entry[1]))
    learning_plan = [entry[2] for entry in plan_entries]
    total_weeks = sum(item.weeks for item in learning_plan)
    summary = semantic.get("overall_comment", "") or "语义分析完成。"
    if cert_check.get("missing") and cert_check.get("is_blocking"):
        summary += f"缺少执业证书（{'、'.join(cert_check['missing'])}），建议优先备考。"
    summary += f"学习计划预计总耗时 {total_weeks} 周。"

    return GapReport(resume_name=resume.name, job_title=job.title,
                     match_score=match_result.match_score, gaps=gaps,
                     learning_plan=learning_plan, summary=summary[:200])


if __name__ == "__main__":
    import sys

    # Windows 控制台默认 GBK，重设 UTF-8 防止 emoji 打印报错
    sys.stdout.reconfigure(encoding="utf-8")

    jobs_path = Path(__file__).parent / "data" / "jobs.json"
    with open(jobs_path, encoding="utf-8") as f:
        first_job = Job(**json.load(f)[0])

    # 故意缺 3 个硬性技能（LLM/LangChain/Prompt工程）的测试简历
    fake_resume = Resume(
        name="张三", education="本科", major="计算机科学", years_of_experience=1,
        skills=["Python", "Git", "Docker"], projects=[], raw_text="测试简历",
    )
    result = calculate_match(fake_resume, first_job)
    report = analyze_gap(fake_resume, first_job, result)

    advice_map = {item.skill: item for item in report.learning_plan}
    print("========== 差距分析报告 ==========")
    print(f"岗位：{report.job_title}")
    print(f"匹配度：{report.match_score} 分")
    for level, title in (("critical", "【🔴 硬缺口】"), ("partial", "【🟡 加分项】"), ("ready", "【🟢 已具备】")):
        print(f"\n{title}")
        index = 0
        for gap in report.gaps:
            if gap.level != level:
                continue
            index += 1
            item = advice_map.get(gap.skill)
            if item:
                print(f"  {index}. {gap.skill} - 预计 {item.weeks} 周")
                print(f"     建议：{item.action}")
                print(f"     资源：{item.resource}")
            else:
                # 学历/经验类差距：没有学习计划项，直接打印说明
                print(f"  {index}. {gap.skill}：{gap.reason}")
    red_total = sum(advice_map[s].weeks for s in result.missing_required if s in advice_map)
    print(f"\n【总览】补齐全部红色缺口预计需要 {red_total} 周。")
    print(f"【总结】{report.summary}")
    print("==================================")