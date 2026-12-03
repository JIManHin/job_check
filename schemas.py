from pydantic import BaseModel, Field
from typing import List, Literal, Optional


class Project(BaseModel):
    name: str
    description: str
    skills_used: List[str]


class Resume(BaseModel):
    name: str
    education: str
    major: str
    years_of_experience: float = Field(default=0)
    skills: List[str]
    projects: List[Project]
    raw_text: str


class Job(BaseModel):
    job_id: str
    title: str
    company_type: str
    required_skills: List[str]
    preferred_skills: List[str]
    min_education: str
    min_experience: float = Field(default=0)
    description: str
    # 爬虫扩展字段（全部带默认值，旧数据无需修改即可加载）
    company: str = ""        # 真实公司名（手工岗位为空，展示时降级用 company_type）
    location: str = ""       # 工作城市
    salary: str = ""         # 薪资范围
    source: str = "manual"   # 数据来源：manual / jobui / csv_import 等
    crawled_at: str = ""     # 抓取时间戳（手工岗位为空）
    industry: str = "AI"     # 所属行业代码（对应 data/industries.json）


class MatchResult(BaseModel):
    match_score: int
    matched_skills: List[str]
    missing_required: List[str]
    missing_preferred: List[str]
    risk_flags: List[str]
    # 各维度计算过程说明（可解释性），供报告生成与雷达图使用
    details: dict[str, str] = Field(default_factory=dict)
    # 混合匹配扩展字段（全部带默认值，旧数据/旧测试零影响）
    skill_score: float = 0.0   # 技能维度分（混合匹配时填充）
    edu_score: float = 0.0     # 学历维度分
    exp_score: float = 0.0     # 经验维度分
    industry: str = "AI"       # 本次匹配使用的行业代码
    semantic_result: dict = Field(default_factory=dict)  # LLM 语义匹配结果（空=未启用/已降级）


class GapItem(BaseModel):
    skill: str
    level: Literal['critical', 'partial', 'ready']
    reason: str


class RoadmapItem(BaseModel):
    skill: str
    action: str    # 具体做什么（动词开头的行动建议）
    resource: str  # 推荐学习资源
    weeks: int     # 预估耗时（周）


class GapReport(BaseModel):
    resume_name: str
    job_title: str
    match_score: int
    gaps: List[GapItem]
    # 学习计划：红色缺口优先，同优先级按 weeks 升序（先做快的）
    learning_plan: List[RoadmapItem]
    # 报告总结（200 字以内）：匹配度评价 + 关键缺口 + 总耗时 + 鼓励
    summary: str = ""


# ---------- LLM 语义匹配输出结构（全部带默认值，容忍模型缺字段） ----------
class SemanticSkillMatch(BaseModel):
    candidate_skill: str = ""
    job_requirement: str = ""
    relevance: float = 0.0
    reason: str = ""


class SemanticMissingSkill(BaseModel):
    requirement: str = ""
    importance: str = "medium"  # high / medium / low
    reason: str = ""
    learning_path: str = ""


class SemanticPartialMatch(BaseModel):
    candidate_skill: str = ""
    job_requirement: str = ""
    gap: str = ""
    relevance: float = 0.0


class CertificationCheck(BaseModel):
    required: List[str] = Field(default_factory=list)
    held: List[str] = Field(default_factory=list)
    missing: List[str] = Field(default_factory=list)
    is_blocking: bool = False


class SemanticMatchResult(BaseModel):
    matched_skills: List[SemanticSkillMatch] = Field(default_factory=list)
    missing_skills: List[SemanticMissingSkill] = Field(default_factory=list)
    partial_matched: List[SemanticPartialMatch] = Field(default_factory=list)
    certification_check: CertificationCheck = Field(default_factory=CertificationCheck)
    skill_score: int = Field(default=0, ge=0, le=100)
    overall_comment: str = ""