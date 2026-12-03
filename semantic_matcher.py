# -*- coding: utf-8 -*-
"""semantic_matcher.py：LLM 语义匹配器

解决 skill_dict.json 无法覆盖全行业技能的问题：
通过 LLM 理解简历技能与岗位要求的语义相关性（如"通过法考"↔"法律职业资格证"）。
任何失败都静默降级返回 None，由调用方回退关键词匹配，绝不让用户看到报错。
"""
import json
import logging
import re

from industry_config import IndustryConfig
from llm_client import call_llm_json, load_prompt
from schemas import Job, Resume, SemanticMatchResult

logger = logging.getLogger(__name__)


def extract_json(text: str) -> dict:
    """从 LLM 响应中提取 JSON：直接解析 → ```json 代码块 → 首个{到末个}，全部失败抛 ValueError"""
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        pass
    # markdown 代码块包裹的情况
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    # 兜底：截取第一个 { 到最后一个 }
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start:end + 1])
    raise ValueError("无法从 LLM 响应中提取 JSON")


def semantic_match(resume: Resume, job: Job, industry_config: IndustryConfig) -> dict | None:
    """调用 LLM 做语义匹配分析。

    返回经 Pydantic 校验的 dict（matched_skills/missing_skills/partial_matched/
    certification_check/skill_score/overall_comment）；失败返回 None 触发降级。
    超时与重试由 llm_client 统一处理（30 秒超时、失败重试 2 次）。
    """
    try:
        resume_skills = ", ".join(resume.skills) if resume.skills else "未提取到技能"
        # Resume 模型无 experiences 字段：用工作年限 + 项目经历替代工作经验
        project_lines = [f"- {p.name}：{p.description}" for p in resume.projects]
        resume_experience = (
            f"工作年限：{resume.years_of_experience:g} 年\n"
            + ("\n".join(project_lines) or "无项目经历")
        )

        # 读取 prompt 模板并填变量（replace 避免 JSON 花括号干扰 format）
        template = load_prompt("semantic_match.txt")
        prompt = (
            template
            .replace("{resume_skills}", resume_skills)
            .replace("{resume_experience}", resume_experience)
            .replace("{job_title}", job.title)
            .replace("{industry}", industry_config.display_name)
            .replace("{job_required_skills}", ", ".join(job.required_skills) or "未指定")
            .replace("{job_description}", job.description[:2000])  # 截断避免超长
            .replace("{certifications}", ", ".join(industry_config.certifications) or "无特定要求")
        )

        raw = call_llm_json("你是一位资深行业招聘专家，只输出 JSON，不要任何解释文字。", prompt)
        # Pydantic 校验（.clinerules 约定）：缺字段补默认，分数越界视为失败降级
        validated = SemanticMatchResult(**raw)
        return validated.model_dump()
    except Exception as exc:
        logger.warning("语义匹配失败，降级为关键词匹配：%s", exc)
        return None