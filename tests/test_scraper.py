# -*- coding: utf-8 -*-
"""scraper.py 的单元测试：字段转换、去重合并、HTML 解析容错、CSV 导入"""
import json
from pathlib import Path

from schemas import Job
from scraper import (
    convert_to_job_schema,
    import_from_csv,
    merge_into_jobs_json,
    parse_job_card,
)


def test_convert_to_job_schema() -> None:
    """原始数据 → Job 结构：学历/经验解析、技能命中、扩展字段齐全"""
    raw = {
        "title": "AI算法工程师", "company": "测试公司", "location": "深圳",
        "salary": "20k-30k", "experience": "3-5年", "education": "硕士",
        "description": "负责 Python 与 PyTorch 的深度学习模型研发，熟悉 Docker 部署。",
    }
    data = convert_to_job_schema(raw)
    job = Job(**data)  # 必须能通过 Pydantic 校验
    assert job.min_education == "硕士"
    assert job.min_experience == 3.0
    assert "Python" in job.required_skills and "PyTorch" in job.required_skills
    assert job.company == "测试公司" and job.location == "深圳"
    assert job.source == "jobui" and job.crawled_at
    assert job.job_id.startswith("crawl_")


def test_convert_edu_exp_variants() -> None:
    """学历/经验边界：应届=0、不限=0、未知学历=不限"""
    assert convert_to_job_schema({"title": "t", "experience": "应届毕业生"})["min_experience"] == 0.0
    assert convert_to_job_schema({"title": "t", "experience": "经验不限"})["min_experience"] == 0.0
    assert convert_to_job_schema({"title": "t", "education": "学历不限"})["min_education"] == "不限"


def test_merge_dedup(tmp_path: Path) -> None:
    """(title, company) 去重：重复导入不重复添加"""
    path = tmp_path / "jobs.json"
    job = convert_to_job_schema({"title": "岗位A", "company": "公司X"})
    assert merge_into_jobs_json([job], str(path)) == 1
    assert merge_into_jobs_json([job], str(path)) == 0  # 第二次全部去重
    # 同名不同公司应视为不同岗位
    job2 = convert_to_job_schema({"title": "岗位A", "company": "公司Y"})
    assert merge_into_jobs_json([job2], str(path)) == 1
    assert len(json.loads(path.read_text(encoding="utf-8"))) == 2


def test_parse_captcha_returns_empty() -> None:
    """验证码页应识别并返回空列表"""
    html = "<html><head><title>验证码验证</title></head><body></body></html>"
    assert parse_job_card(html) == []


def test_parse_job_card_fields() -> None:
    """标准卡片结构提取字段，缺失字段给默认值"""
    html = """
    <div class="job-item">
      <a class="job-name" href="/job/1">AI工程师</a>
      <span class="company-name">某公司</span>
      <span class="salary">20k-30k</span>
      <p class="job-desc">Python 开发</p>
    </div>
    """
    jobs = parse_job_card(html)
    assert len(jobs) == 1
    assert jobs[0]["title"] == "AI工程师"
    assert jobs[0]["company"] == "某公司"
    assert jobs[0]["location"] == ""  # 缺失字段默认空串
    assert jobs[0]["link"] == "/job/1"


def test_import_from_csv(tmp_path: Path) -> None:
    """CSV 导入：来源标记 csv_import，缺失文件返回 0"""
    csv_file = tmp_path / "in.csv"
    csv_file.write_text(
        "title,company,location,salary,experience,education,description\n"
        "测试岗位,测试公司,北京,10k-20k,1-3年,本科,Python 数据分析\n",
        encoding="utf-8",
    )
    jobs_file = tmp_path / "jobs.json"
    # 验证转换+合并链路（合并目标指向临时文件，不污染真实 jobs.json）
    import csv as csv_mod

    with open(csv_file, encoding="utf-8-sig", newline="") as f:
        rows = list(csv_mod.DictReader(f))
    data = convert_to_job_schema({**rows[0], "source": "csv_import"})
    assert merge_into_jobs_json([data], str(jobs_file)) == 1
    saved = json.loads(jobs_file.read_text(encoding="utf-8"))[0]
    assert saved["source"] == "csv_import"
    assert import_from_csv(tmp_path / "absent.csv") == 0