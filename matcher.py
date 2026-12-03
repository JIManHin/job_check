# -*- coding: utf-8 -*-
"""matcher.py：简历-岗位匹配核心算法（纯确定性代码，禁止调用 LLM）

三维加权评分模型：总分 = 技能分×50% + 学历分×30% + 经验分×20%
权重设计理由：
- 技能 50%：技能是岗位胜任力的核心硬实力，占最大权重；
- 学历 30%：学历是招聘中常见的硬性筛选条件，但允许低一级者用能力弥补，
  因此给较高权重而不做一票否决；
- 经验 20%：经验可以被高质量项目部分替代（尤其对校招/转行者），权重最低。
"""
import json
import re
from pathlib import Path

from schemas import Job, MatchResult, Resume
from utils import normalize_skill

# 学历等级映射：博士=4，硕士=3，本科=2，大专=1，其他=0
EDUCATION_LEVELS: dict[str, int] = {"博士": 4, "硕士": 3, "本科": 2, "大专": 1}


def _normalize_skill(skill: str) -> str:
    """比对用 key：先走 utils 统一标准化（词典映射），再转小写。

    简历侧与岗位侧都经过同一函数，'pytorch'/'Torch'/'PyTorch' 均视为同一技能。
    """
    return normalize_skill(skill).lower()


def _education_level(education: str) -> int:
    """把学历字符串映射为等级数字，未知学历按 0 处理"""
    return EDUCATION_LEVELS.get(education.strip(), 0)


def _clamp(score: float) -> float:
    """把分数限制在 0~100 之间"""
    return max(0.0, min(100.0, score))


def calculate_match(resume: Resume, job: Job) -> MatchResult:
    """计算简历与岗位的匹配结果（三维加权评分）"""
    # ---------- A. 技能匹配（权重 50%） ----------
    resume_skill_set: set[str] = {_normalize_skill(s) for s in resume.skills}
    # 命中/未命中列表保留岗位 JD 里的原始写法，方便展示
    matched_skills: list[str] = [
        s for s in job.required_skills if _normalize_skill(s) in resume_skill_set
    ]
    missing_required: list[str] = [
        s for s in job.required_skills if _normalize_skill(s) not in resume_skill_set
    ]
    missing_preferred: list[str] = [
        s for s in job.preferred_skills if _normalize_skill(s) not in resume_skill_set
    ]

    if not job.required_skills:
        # 岗位没列核心技能：避免除零，直接给满分
        skill_score = 100.0
        skill_detail = "岗位未列出核心技能，技能分按满分计"
    elif not resume.skills:
        # 简历没有任何技能：技能分为 0
        skill_score = 0.0
        skill_detail = "简历未提供技能，技能分为0"
    else:
        hit_rate = len(matched_skills) / len(job.required_skills)
        skill_score = hit_rate * 100
        skill_detail = f"命中{len(matched_skills)}/{len(job.required_skills)}个核心技能"
    skill_score = _clamp(skill_score)

    # ---------- B. 学历匹配（权重 30%） ----------
    resume_level = _education_level(resume.education)
    min_level = _education_level(job.min_education)
    if resume_level >= min_level:
        edu_score = 100.0
        edu_detail = f"{resume.education}满足岗位最低学历要求{job.min_education}，学历分100"
    elif resume_level == min_level - 1:
        # 低一级：扣分但不淘汰
        edu_score = 60.0
        edu_detail = f"{resume.education}投{job.min_education}岗，低一级，学历分60"
    else:
        # 低两级及以上
        edu_score = 30.0
        edu_detail = f"{resume.education}投{job.min_education}岗，低两级及以上，学历分30"
    edu_score = _clamp(edu_score)

    # ---------- C. 经验匹配（权重 20%） ----------
    exp_gap = job.min_experience - resume.years_of_experience
    if exp_gap <= 0:
        exp_score = 100.0
        exp_detail = f"{resume.years_of_experience}年经验，满足岗位要求{job.min_experience}年，经验分100"
    elif exp_gap <= 1:
        exp_score = 80.0
        exp_detail = f"{resume.years_of_experience}年经验，要求{job.min_experience}年，差{exp_gap:g}年（1年以内），经验分80"
    elif exp_gap <= 2:
        exp_score = 60.0
        exp_detail = f"{resume.years_of_experience}年经验，要求{job.min_experience}年，差{exp_gap:g}年（2年以内），经验分60"
    else:
        exp_score = 40.0
        exp_detail = f"{resume.years_of_experience}年经验，要求{job.min_experience}年，差{exp_gap:g}年（超过2年），经验分40"
    exp_score = _clamp(exp_score)

    # ---------- 硬条件风险提示（不淘汰，只提示） ----------
    risk_flags: list[str] = []
    if resume_level < min_level:
        risk_flags.append(f"学历不满足：岗位最低要求{job.min_education}，简历为{resume.education}")
    if exp_gap > 0:
        risk_flags.append(f"经验不足：岗位要求{job.min_experience}年，简历{resume.years_of_experience}年")

    # ---------- 加权汇总（50% / 30% / 20%） ----------
    total = skill_score * 0.5 + edu_score * 0.3 + exp_score * 0.2
    match_score = int(round(_clamp(total)))

    return MatchResult(
        match_score=match_score,
        matched_skills=matched_skills,
        missing_required=missing_required,
        missing_preferred=missing_preferred,
        risk_flags=risk_flags,
        details={
            "skill_detail": skill_detail,
            "edu_detail": edu_detail,
            "exp_detail": exp_detail,
        },
    )


def match_hybrid(resume: Resume, job: Job, industry_code: str = "AI", use_llm: bool = True) -> MatchResult:
    """混合匹配：关键词层 + LLM 语义层，按行业配置加权（不修改原 calculate_match）。

    策略：
    1. 先跑关键词匹配（快速，覆盖 skill_dict 已知技能）
    2. 启用 LLM 且（非 AI 行业 或 关键词覆盖率 < 50%）时追加语义匹配
    3. 技能分融合：关键词 40% + 语义 60%；语义失败静默降级为纯关键词
    4. 总分按行业权重加权；持证行业缺证封顶 40 分
    """
    from industry_config import get_industry
    from semantic_matcher import semantic_match

    industry = get_industry(industry_code)
    keyword_result = calculate_match(resume, job)

    # 关键词层三维分（与报告/界面同一推导口径）
    if not job.required_skills:
        keyword_skill = 100.0
    elif not resume.skills:
        keyword_skill = 0.0
    else:
        keyword_skill = len(keyword_result.matched_skills) / len(job.required_skills) * 100

    def _parse(detail_key: str, flag_word: str) -> float:
        match = re.search(r"分(\d+)", keyword_result.details.get(detail_key, ""))
        if match:
            return float(match.group(1))
        return 60.0 if any(flag_word in f for f in keyword_result.risk_flags) else 100.0

    edu_score = _parse("edu_detail", "学历")
    exp_score = _parse("exp_detail", "经验")

    # 是否需要语义层：启用 LLM 且（非 AI 行业 或 覆盖率低于 50%）
    coverage = keyword_skill / 100
    need_semantic = use_llm and (industry_code != "AI" or coverage < 0.5)
    semantic_result = semantic_match(resume, job, industry) if need_semantic else None

    # 融合技能分：关键词 40% + 语义 60%；降级时纯关键词
    if semantic_result:
        final_skill = keyword_skill * 0.4 + float(semantic_result.get("skill_score", 0)) * 0.6
    else:
        final_skill = keyword_skill

    total = (final_skill * industry.skill_weight
             + edu_score * industry.edu_weight
             + exp_score * industry.exp_weight)

    risk_flags = list(keyword_result.risk_flags)
    # 持证上岗行业：缺证直接封顶 40 分
    if industry.license_required and semantic_result:
        cert_check = semantic_result.get("certification_check", {})
        if cert_check.get("is_blocking") and cert_check.get("missing"):
            total = min(total, 40.0)
            risk_flags.append("持证上岗行业：缺少 " + "、".join(cert_check["missing"]))

    details = dict(keyword_result.details)
    semantic_note = f" + 语义{semantic_result.get('skill_score', 0)}" if semantic_result else ""
    details["skill_detail"] = f"混合技能分{final_skill:.0f}（关键词{keyword_skill:.0f}{semantic_note}）"
    details["industry_detail"] = (f"{industry.display_name}行业权重："
                                  f"技能{industry.skill_weight:.0%} / 学历{industry.edu_weight:.0%} / 经验{industry.exp_weight:.0%}")

    return MatchResult(
        match_score=int(round(max(0.0, min(100.0, total)))),
        matched_skills=keyword_result.matched_skills,
        missing_required=keyword_result.missing_required,
        missing_preferred=keyword_result.missing_preferred,
        risk_flags=risk_flags,
        details=details,
        skill_score=round(final_skill, 1),
        edu_score=edu_score,
        exp_score=exp_score,
        industry=industry_code,
        semantic_result=semantic_result or {},
    )


if __name__ == "__main__":
    # 手动测试块：读取 data/jobs.json 第一个岗位，构造假简历验证输出
    jobs_path = Path(__file__).parent / "data" / "jobs.json"
    with open(jobs_path, encoding="utf-8") as f:
        first_job = Job(**json.load(f)[0])

    fake_resume = Resume(
        name="张三",
        education="本科",
        major="计算机科学",
        years_of_experience=1,
        skills=["Python", "pytorch ", "深度学习"],  # 故意混入小写和空格，验证标准化
        projects=[],
        raw_text="张三，熟悉 Python 和 PyTorch，做过图像分类项目。",
    )
    result = calculate_match(fake_resume, first_job)
    print(result.model_dump_json(indent=2))