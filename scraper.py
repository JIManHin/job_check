# -*- coding: utf-8 -*-
"""scraper.py：岗位数据爬虫 + 本地 CSV 导入降级方案

⚠️ 实测说明（2026-12-03 探测，见函数注释）：
- jobui.com：请求被重定向到 valid.php 验证码页，无法免登录抓取
- m.lagou.com：返回纯 JS 空壳，无 __INITIAL_STATE__，数据走加密接口
- liepin.com：React 空壳页，岗位列表容器为空，数据走受保护 API
三站均不可用，按预案启用「本地 CSV 导入」降级：scrape_and_update 抓取失败时
自动从 data/jobs_import.csv 导入。爬虫函数保留，站点策略变化时可直接复用。
"""
import csv
import hashlib
import json
import random
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from pydantic import ValidationError

from schemas import Job

PROJECT_ROOT = Path(__file__).parent
SKILL_DICT_PATH = PROJECT_ROOT / "data" / "skill_dict.json"
CSV_PATH = PROJECT_ROOT / "data" / "jobs_import.csv"

# 完整浏览器请求头伪装
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}


def parse_job_card(html: str) -> list[dict]:
    """解析岗位卡片 HTML → 原始 dict 列表。

    注意：jobui 实际结构因验证码拦截未能线上确认，选择器按常见卡片结构实现，
    每个字段独立容错，缺失给默认值；命中验证码页直接返回空列表。
    """
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find("title")
    if title_tag and ("验证" in title_tag.get_text() or "captcha" in title_tag.get_text().lower()):
        print("疑似被反爬拦截（验证码页），建议更换站点")
        return []

    cards = soup.select("div.job-seo-list-one") or soup.select("div.job-item")

    def _text(card: object, *selectors: str) -> str:
        """按候选选择器依次取文本，全部缺失返回空串"""
        for selector in selectors:
            node = card.select_one(selector)
            if node:
                return node.get_text(strip=True)
        return ""

    results: list[dict] = []
    for card in cards:
        try:
            link_node = card.select_one("a.job-name") or card.select_one("h3 a") or card.select_one("a")
            results.append({
                "title": _text(card, "a.job-name", "h3 a", "a"),
                "company": _text(card, ".company-name", ".company"),
                "salary": _text(card, ".salary", ".job-salary"),
                "location": _text(card, ".city", ".job-city"),
                "experience": _text(card, ".exp", ".job-exp"),
                "education": _text(card, ".edu", ".job-edu"),
                "description": _text(card, ".job-desc", ".desc", "p"),
                "link": (link_node.get("href") or "") if link_node else "",
            })
        except Exception as exc:
            print(f"解析卡片失败，跳过：{exc}")
    return results


def fetch_job_list(keyword: str, page: int = 1) -> list[dict]:
    """请求 jobui 搜索页并解析；失败重试 2 次（指数退避），拦截时返回空列表"""
    url = f"https://www.jobui.com/jobs?keyword={quote(keyword)}&page={page}"
    for attempt in range(3):  # 1 次正常 + 2 次重试
        try:
            resp = requests.get(url, headers=HEADERS, timeout=10)
            # requests 自动跟随重定向：用最终 URL 和标题识别验证码拦截
            if resp.status_code in (403, 302) or "valid.php" in resp.url:
                print("疑似被反爬拦截，建议更换站点")
                return []
            if resp.status_code != 200:
                print(f"警告：第 {page} 页返回状态码 {resp.status_code}")
            else:
                jobs = parse_job_card(resp.text)
                print(f"第 {page} 页获取到 {len(jobs)} 个岗位")
                return jobs
        except requests.RequestException as exc:
            print(f"请求失败（第 {attempt + 1} 次尝试）：{exc}")
        time.sleep((2 ** attempt) + random.uniform(0, 1))  # 指数退避
    return []


def _parse_education(text: str) -> str:
    """学历要求解析：博士/硕士/本科/大专，其余（含不限）→ 不限"""
    for level in ("博士", "硕士", "本科", "大专"):
        if level in str(text):
            return level
    return "不限"


def _parse_years(text: str) -> float:
    """经验要求解析成数字：应届/在校/不限=0，'3-5年'取下限 3"""
    text = str(text)
    if any(word in text for word in ("应届", "在校", "不限", "无经验")):
        return 0.0
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    return float(match.group(1)) if match else 0.0


def convert_to_job_schema(raw: dict) -> dict:
    """原始爬取数据 → 项目 Job 结构（含爬虫扩展字段）"""
    title = str(raw.get("title") or "").strip()
    company = str(raw.get("company") or "").strip()
    description = str(raw.get("description") or "").strip()
    if len(description) < 20:
        # JD 摘要太短：用岗位名补充，避免描述空洞
        description = f"{title}。{description}".strip("。") + "。"

    # 用 skill_dict.json 在 标题+JD 文本里做关键词命中，提取标准技能名
    skills: list[str] = []
    if SKILL_DICT_PATH.exists():
        try:
            mapping = json.loads(SKILL_DICT_PATH.read_text(encoding="utf-8"))
            text = f"{title} {description}".lower()
            for key, canonical in mapping.items():
                if key and key in text and canonical not in skills:
                    skills.append(canonical)
        except (json.JSONDecodeError, AttributeError) as exc:
            print(f"技能词典加载失败，跳过技能提取：{exc}")
    skills = skills[:8]  # 上限 8 个，避免长 JD 把整本词典都命中

    return {
        "job_id": str(raw.get("job_id") or "crawl_" + hashlib.md5(f"{title}{company}".encode("utf-8")).hexdigest()[:12]),
        "title": title,
        "company_type": str(raw.get("company_type") or "未知"),
        "required_skills": skills,
        "preferred_skills": [],
        "min_education": _parse_education(raw.get("education", "")),
        "min_experience": _parse_years(raw.get("experience", "")),
        "description": description or title,
        "company": company,
        "location": str(raw.get("location") or "").strip(),
        "salary": str(raw.get("salary") or "").strip(),
        "source": str(raw.get("source") or "jobui"),
        "crawled_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "industry": str(raw.get("industry") or "AI"),
    }


def merge_into_jobs_json(new_jobs: list[dict], path: str = "data/jobs.json") -> int:
    """校验 + 去重合并进 jobs.json；以 (title, company) 为唯一键，返回新增数量"""
    jobs_path = Path(path)
    existing: list[dict] = []
    if jobs_path.exists():
        with open(jobs_path, encoding="utf-8") as f:
            existing = json.load(f)
    seen = {(j.get("title", ""), j.get("company", "")) for j in existing}

    added = 0
    for raw in new_jobs:
        try:
            job = Job(**raw)  # Pydantic 校验，坏数据跳过不中断
        except ValidationError as exc:
            print(f"跳过不合法岗位 {raw.get('title', '?')}：{exc.errors()[0]['msg']}")
            continue
        key = (job.title, job.company)
        if not job.title or key in seen:
            continue
        seen.add(key)
        existing.append(job.model_dump())
        added += 1

    with open(jobs_path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    print(f"新增 {added} 个岗位，当前共 {len(existing)} 个")
    return added


def import_from_csv(path: str | Path = CSV_PATH) -> int:
    """降级方案：从本地 CSV 导入岗位（列：title/company/location/salary/experience/education/description）"""
    csv_path = Path(path)
    if not csv_path.exists():
        print(f"CSV 文件不存在：{csv_path}")
        return 0
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    new_jobs = [convert_to_job_schema({**row, "source": "csv_import"}) for row in rows]
    return merge_into_jobs_json(new_jobs)


def scrape_and_update(keyword: str = "AI工程师") -> int:
    """主入口：抓 1-3 页 → 合并；全部失败时自动降级为 CSV 导入，返回新增数量"""
    collected: list[dict] = []
    for page in range(1, 4):
        try:
            page_jobs = fetch_job_list(keyword, page)
            collected.extend(page_jobs)
            if not page_jobs:
                break  # 空页/被拦截：不再翻后续页
        except Exception as exc:
            print(f"第 {page} 页抓取异常，跳过：{exc}")
        time.sleep(random.uniform(1, 3))  # 模拟人工间隔

    if collected:
        return merge_into_jobs_json([convert_to_job_schema(r) for r in collected])

    # 降级：三站实测均被反爬拦截或为 JS 空壳（见模块注释），改用本地 CSV
    print("线上抓取无结果（反爬拦截/JS 空壳），启用本地 CSV 导入降级方案")
    return import_from_csv()


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")

    count = scrape_and_update("AI工程师")
    print(f"本次新增：{count}")

    with open(PROJECT_ROOT / "data" / "jobs.json", encoding="utf-8") as f:
        all_jobs = json.load(f)
    print("最后 3 个岗位：")
    for item in all_jobs[-3:]:
        print(f"  {item['title']} | {item.get('company') or item['company_type']} | "
              f"{item.get('location', '')} | {item.get('salary', '')} | 来源 {item.get('source')}")

    # 确认新岗位能被 matcher 正常处理
    from matcher import calculate_match
    from schemas import Resume

    last_job = Job(**all_jobs[-1])
    test_resume = Resume(name="测试", education="本科", major="计算机", years_of_experience=1,
                         skills=["Python", "PyTorch", "深度学习"], projects=[], raw_text="测试")
    result = calculate_match(test_resume, last_job)
    print(f"matcher 验证：{last_job.title} → {result.match_score} 分，处理正常")