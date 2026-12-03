# -*- coding: utf-8 -*-
"""resume_parser.py：简历解析模块（PDF/Word/TXT → Resume 对象）

流程：extract_text 提取纯文本 → llm_client 调大模型出 JSON
     → normalize_skills 技能对齐 → Pydantic 校验（失败重试最多 2 次）
容错约定：
- 文件不存在/格式不支持：抛 ValueError（调用方需要明确知道文件问题）
- 大模型调用失败/多次校验失败：返回空 Resume 对象（不返回 None），并记录日志
"""
import logging
from pathlib import Path
from typing import Any

from llm_client import call_llm_json, load_prompt
from schemas import Resume
from utils import normalize_skills as _shared_normalize_skills

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent
MAX_VALIDATE_RETRIES = 2  # Pydantic 校验失败最多重试 2 次（.clinerules 约定）


def extract_text(file_path: str) -> str:
    """从 .pdf / .docx / .txt 文件提取纯文本"""
    path = Path(file_path)
    if not path.exists():
        raise ValueError(f"文件不存在：{file_path}")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        # PDF 用 pdfplumber（中文支持好）
        import pdfplumber

        pages: list[str] = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
        return "\n".join(pages)
    if suffix == ".docx":
        # Word 用 python-docx，逐段落提取
        from docx import Document

        doc = Document(str(path))
        return "\n".join(p.text for p in doc.paragraphs)
    if suffix == ".txt":
        # TXT 依次尝试 utf-8 → gbk → latin-1（latin-1 不会解码失败，兜底）
        for encoding in ("utf-8", "gbk", "latin-1"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
    raise ValueError(f"不支持的文件格式：{suffix}（仅支持 .pdf / .docx / .txt）")


def normalize_skills(skills: list[str]) -> list[str]:
    """技能名标准化：委托 utils 共用实现（词典映射 + 标题化兜底 + 去重保序）

    与 matcher.py 使用同一套逻辑，保证简历侧与岗位侧标准名一致。
    """
    return _shared_normalize_skills(skills)


def _empty_resume(raw_text: str = "") -> Resume:
    """构造空 Resume（大模型失败时的兜底返回值）"""
    return Resume(
        name="", education="", major="", years_of_experience=0,
        skills=[], projects=[], raw_text=raw_text,
    )


def _sanitize(data: dict[str, Any], raw_text: str) -> dict[str, Any]:
    """给 LLM 输出补缺省值：缺失字段用空串/空列表/0 填充，避免校验崩溃"""
    projects: list[dict[str, Any]] = []
    for item in data.get("projects") or []:
        if isinstance(item, dict):
            projects.append({
                "name": str(item.get("name") or ""),
                "description": str(item.get("description") or ""),
                "skills_used": normalize_skills([str(s) for s in (item.get("skills_used") or [])]),
            })
    try:
        years = float(data.get("years_of_experience") or 0)
    except (TypeError, ValueError):
        years = 0.0
    return {
        "name": str(data.get("name") or ""),
        "education": str(data.get("education") or ""),
        "major": str(data.get("major") or ""),
        "years_of_experience": years,
        "skills": normalize_skills([str(s) for s in (data.get("skills") or [])]),
        "projects": projects,
        "raw_text": raw_text,  # 原文由程序回填，不信任模型输出
    }


def parse_resume(file_path: str) -> Resume:
    """主入口：文件路径 → Resume 对象"""
    text = extract_text(file_path)
    system_prompt = load_prompt("resume_parse_system.txt")
    # 用 replace 填变量，避免 prompt 中 JSON 示例的花括号干扰 format
    user_prompt = load_prompt("resume_parse_user.txt").replace("{resume_text}", text)
    for attempt in range(MAX_VALIDATE_RETRIES + 1):
        try:
            data = call_llm_json(system_prompt, user_prompt)
            return Resume(**_sanitize(data, text))
        except RuntimeError as exc:
            # 配置缺失或网络重试已耗尽：再试无意义，直接兜底
            logger.error("大模型调用失败，返回空 Resume：%s", exc)
            return _empty_resume(text)
        except Exception as exc:
            # JSON 结构/Pydantic 校验失败：按约定重试最多 2 次
            logger.warning("第 %d 次解析/校验失败：%s", attempt + 1, exc)
    logger.error("多次解析失败，返回空 Resume")
    return _empty_resume(text)


if __name__ == "__main__":
    import sys

    from config import has_llm

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if not has_llm():
        print("未配置 LLM_API_KEY（Streamlit secrets 或环境变量），无法进行真实解析测试。例如：")
        print('  PowerShell: $env:LLM_API_KEY = "sk-你的Key"')
        sys.exit(1)

    pdf_path = PROJECT_ROOT / "test_resume.pdf"
    if pdf_path.exists():
        target = str(pdf_path)
    else:
        # 没有测试 PDF 就创建一个简单的测试文本文件
        txt_path = PROJECT_ROOT / "test_resume.txt"
        txt_path.write_text(
            "张三\n本科，计算机科学专业，2年工作经验\n"
            "技能：Python、PyTorch、SQL\n"
            "项目：图像分类项目，使用 PyTorch 训练 ResNet 完成图像分类，准确率95%。",
            encoding="utf-8",
        )
        target = str(txt_path)

    resume = parse_resume(target)
    print("解析结果：")
    for field in ("name", "education", "major", "years_of_experience", "skills", "projects", "raw_text"):
        print(f"  {field} = {getattr(resume, field)!r}")