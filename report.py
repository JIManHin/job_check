# -*- coding: utf-8 -*-
"""report.py：可下载报告生成（Markdown 纯字符串拼接 / PDF 用 reportlab）

中文支持：启动时自动探测并注册系统中文字体；PDF 内不使用 emoji（会显示为方块），
用彩色 ●/■ 符号代替。维度得分推导与 app.py 一致，保证报告与界面显示相同。
"""
import os
import re
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from schemas import GapReport, Job, MatchResult, Resume

# 配色与界面一致（本模块规格）：红/黄/绿/主蓝
_RED = "#ff4d4f"
_YELLOW = "#faad14"
_GREEN = "#52c41a"
_BLUE = "#1f77ff"


def register_chinese_font() -> str | None:
    """自动探测并注册系统中文字体，返回字体名，失败返回 None"""
    # 按优先级尝试的字体路径（Windows / macOS / Linux）
    font_candidates = [
        ("msyh", "C:/Windows/Fonts/msyh.ttc"),        # 微软雅黑
        ("simhei", "C:/Windows/Fonts/simhei.ttf"),    # 黑体
        ("simsun", "C:/Windows/Fonts/simsun.ttc"),    # 宋体
        ("PingFang", "/System/Library/Fonts/PingFang.ttc"),  # macOS
        ("NotoSansSC", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),  # Linux
    ]
    for font_name, font_path in font_candidates:
        if os.path.exists(font_path):
            try:
                # .ttc 是字体集合，需要 subfontIndex 取第一个子字体
                if font_path.lower().endswith(".ttc"):
                    pdfmetrics.registerFont(TTFont(font_name, font_path, subfontIndex=0))
                else:
                    pdfmetrics.registerFont(TTFont(font_name, font_path))
                # 关键：把粗体/斜体都映射回中文字体，避免 <b> 回退 Helvetica 出现方块
                pdfmetrics.registerFontFamily(font_name, normal=font_name, bold=font_name,
                                              italic=font_name, boldItalic=font_name)
                return font_name
            except Exception:
                continue
    return None


CHINESE_FONT = register_chinese_font()


def _dimension_scores(resume: Resume, job: Job, match_result: MatchResult) -> dict[str, float]:
    """三维展示分（与 app.py 相同推导）：技能=命中率；学历/经验从 details 提取，缺失按 risk_flags 兜底"""
    if not job.required_skills:
        skill = 100.0
    elif not resume.skills:
        skill = 0.0
    else:
        skill = len(match_result.matched_skills) / len(job.required_skills) * 100

    def _parse(detail_key: str, flag_word: str) -> float:
        match = re.search(r"分(\d+)", match_result.details.get(detail_key, ""))
        if match:
            return float(match.group(1))
        return 60.0 if any(flag_word in f for f in match_result.risk_flags) else 100.0

    return {"技能匹配": skill, "学历匹配": _parse("edu_detail", "学历"), "经验匹配": _parse("exp_detail", "经验")}


def _rating(score: int) -> str:
    """分数评价等级"""
    return "优秀" if score >= 80 else ("良好" if score >= 60 else "需重点提升")


def _score_color(score: int) -> str:
    """总分颜色：≥80 绿 / 60-79 橙 / <60 红"""
    return _GREEN if score >= 80 else (_YELLOW if score >= 60 else _RED)


def build_markdown_report(resume: Resume, job: Job, match_result: MatchResult, gap_report: GapReport) -> str:
    """生成 Markdown 报告（纯字符串拼接，不依赖额外库）"""
    scores = _dimension_scores(resume, job, match_result)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# AI 求职体检报告",
        "",
        f"**生成时间**：{now}",
        f"**候选人**：{resume.name or '匿名'}",
        f"**目标岗位**：{job.title} - {job.company_type}",
        "",
        "---",
        "",
        "## 📊 匹配概览",
        "",
        f"**总分：{match_result.match_score} 分**（{_rating(match_result.match_score)}）",
        "",
        "| 维度 | 得分 |",
        "|---|---|",
    ]
    for name, value in scores.items():
        lines.append(f"| {name} | {value:.0f} |")
    lines += ["", f"**总结**：{gap_report.summary}", "", "---", "", "## 🎯 差距分析", ""]
    sections = [("critical", "### 🔴 硬缺口（必须补）"), ("partial", "### 🟡 加分项（建议补）"), ("ready", "### 🟢 已具备（继续保持）")]
    for level, heading in sections:
        items = [g for g in gap_report.gaps if g.level == level]
        if items:
            lines += [heading]
            lines += [f"- **{g.skill}**：{g.reason}" for g in items]
            lines.append("")
    lines += ["---", "", "## 📅 学习计划", "", "| 序号 | 技能 | 具体行动 | 学习资源 | 预计周数 |", "|---|---|---|---|---|"]
    for index, item in enumerate(gap_report.learning_plan, start=1):
        lines.append(f"| {index} | {item.skill} | {item.action} | {item.resource} | {item.weeks} |")
    total = sum(i.weeks for i in gap_report.learning_plan)
    lines += ["", f"**预计总耗时**：{total} 周", "", "---", "", "*本报告由 AI 求职体检系统自动生成*"]
    return "\n".join(lines)


def build_pdf_report(resume: Resume, job: Job, match_result: MatchResult, gap_report: GapReport) -> bytes:
    """生成 PDF 报告（A4、2cm 边距、页脚页码；全部使用中文字体，不用 emoji）"""
    if CHINESE_FONT is None:
        raise RuntimeError("系统中未找到可用中文字体，无法生成 PDF")
    font = CHINESE_FONT
    buffer = BytesIO()
    page_w, _ = A4
    content_w = page_w - 4 * cm  # A4 宽度减去左右各 2cm 边距

    def _footer(canvas: object, doc: object) -> None:
        """页脚：左侧报告名，右侧页码"""
        canvas.saveState()
        canvas.setFont(font, 8)
        canvas.setFillColor(colors.HexColor("#888888"))
        canvas.drawString(2 * cm, 1.2 * cm, "AI 求职体检报告")
        canvas.drawRightString(page_w - 2 * cm, 1.2 * cm, f"第 {doc.page} 页")
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm, title="AI 求职体检报告")

    def _style(size: float, color: str = "#333333", align: int = 0, space_after: float = 6) -> ParagraphStyle:
        """统一段落样式：中文字体 + 1.5 倍行距"""
        return ParagraphStyle(name=f"s{size}-{color}-{align}", fontName=font, fontSize=size,
                              leading=size * 1.5, textColor=colors.HexColor(color),
                              alignment=align, spaceAfter=space_after)

    body = _style(10.5)
    cell = _style(9, space_after=0)
    h2 = _style(14, _BLUE, space_after=8)
    story: list = []

    # ---------- 标题区 ----------
    story.append(Paragraph("AI 求职体检报告", _style(20, "#1a1a1a", align=1, space_after=8)))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    story.append(Paragraph(
        f"候选人：{escape(resume.name or '匿名')} ｜ 目标岗位：{escape(job.title)} - {escape(job.company_type)} ｜ 生成时间：{now}",
        _style(10, "#888888", align=1)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dddddd"),
                            spaceBefore=6, spaceAfter=12))

    # ---------- 匹配概览 ----------
    story.append(Paragraph("■ 匹配概览", h2))
    score = match_result.match_score
    story.append(Paragraph(
        f'<font size="24" color="{_score_color(score)}">{score} 分</font>　{_rating(score)}', _style(12)))
    scores = _dimension_scores(resume, job, match_result)
    overview = Table([["维度", "得分"]] + [[k, f"{v:.0f}"] for k, v in scores.items()],
                     colWidths=[content_w * 0.5, content_w * 0.5])
    overview.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f2f6")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(overview)
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"总结：{escape(gap_report.summary)}", body))
    story.append(Spacer(1, 10))

    # ---------- 差距分析（彩色左边框卡片，Table 模拟） ----------
    story.append(Paragraph("■ 差距分析", h2))
    groups = [
        ("critical", "● 硬缺口（必须补）", _RED, "#fff1f0"),
        ("partial", "● 加分项（建议补）", _YELLOW, "#fffbe6"),
        ("ready", "● 已具备（继续保持）", _GREEN, "#f6ffed"),
    ]
    for level, heading, color_hex, bg in groups:
        items = [g for g in gap_report.gaps if g.level == level]
        if not items:
            continue
        story.append(Paragraph(heading, _style(12, color_hex)))
        for gap in items:
            para = Paragraph(f"<b>{escape(gap.skill)}</b>：{escape(gap.reason)}", body)
            card = Table([[para]], colWidths=[content_w])
            card.setStyle(TableStyle([
                ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(color_hex)),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
                ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]))
            story.append(card)
            story.append(Spacer(1, 6))
    story.append(Spacer(1, 6))

    # ---------- 学习计划（行动/资源列用 Paragraph 自动换行） ----------
    story.append(Paragraph("■ 学习计划", h2))
    rows: list = [["序号", "技能", "具体行动", "学习资源", "预计周数"]]
    for index, item in enumerate(gap_report.learning_plan, start=1):
        rows.append([str(index), Paragraph(escape(item.skill), cell),
                     Paragraph(escape(item.action), cell), Paragraph(escape(item.resource), cell),
                     str(item.weeks)])
    plan = Table(rows, colWidths=[content_w * p for p in (0.08, 0.18, 0.34, 0.28, 0.12)], repeatRows=1)
    plan.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f2f6")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(plan)
    total = sum(i.weeks for i in gap_report.learning_plan)
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"<b>预计总耗时：{total} 周</b>", body))
    story.append(Spacer(1, 12))
    story.append(Paragraph("本报告由 AI 求职体检系统自动生成", _style(8, "#888888", align=1)))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
def build_comparison_markdown(comparisons: list) -> str:
    """生成多岗位对比的 Markdown 报告（元素为 comparator.JobComparison，鸭子类型避免循环导入）"""
    lines = [
        "# 岗位对比分析报告",
        f"\n**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"\n**对比岗位数**：{len(comparisons)}",
        "\n---\n",
        "## 🏆 匹配度排名\n",
        "| 排名 | 岗位 | 公司 | 总分 | 技能 | 学历 | 经验 |",
        "|---|---|---|---|---|---|---|",
    ]
    for index, comp in enumerate(comparisons, start=1):
        lines.append(
            f"| {index} | {comp.job_title} | {comp.company} | {comp.total_score:.0f} "
            f"| {comp.skill_score:.0f} | {comp.edu_score:.0f} | {comp.exp_score:.0f} |")
    if not comparisons:
        return "\n".join(lines)

    lines.append("\n---\n\n## 🔍 各岗位缺口详情\n")
    for index, comp in enumerate(comparisons, start=1):
        lines.append(f"### #{index} {comp.job_title} - {comp.company}（{comp.total_score:.0f}分）\n")
        if comp.top_gaps:
            lines.append("**Top 缺口**：")
            lines.extend(f"- {gap}" for gap in comp.top_gaps)
        else:
            lines.append("✅ 无明显缺口")
        lines.append(f"\n**总结**：{comp.gap_report.summary}\n")

    best = comparisons[0]
    lines.extend([
        "---\n\n## 💡 推荐结论\n",
        f"**最匹配岗位**：{best.job_title} - {best.company}（{best.total_score:.0f}分）\n",
        "**建议**：优先投递该岗位，同时针对缺口技能进行短期强化。",
    ])
    return "\n".join(lines)


def build_comparison_pdf(comparisons: list, resume_name: str = "") -> bytes:
    """生成多岗位对比 PDF 报告：排名表（前三 ★ 标记、冠军行高亮）+ 缺口详情 + 推荐结论。

    元素为 comparator.JobComparison（鸭子类型避免循环导入）；PDF 内不用 emoji。
    """
    if CHINESE_FONT is None:
        raise RuntimeError("系统中未找到可用中文字体，无法生成 PDF")
    if not comparisons:
        raise ValueError("没有可对比的岗位")
    font = CHINESE_FONT
    buffer = BytesIO()
    page_w, _ = A4
    content_w = page_w - 4 * cm

    def _footer(canvas: object, doc: object) -> None:
        """页脚：左侧报告名，右侧页码"""
        canvas.saveState()
        canvas.setFont(font, 8)
        canvas.setFillColor(colors.HexColor("#888888"))
        canvas.drawString(2 * cm, 1.2 * cm, "岗位对比分析报告")
        canvas.drawRightString(page_w - 2 * cm, 1.2 * cm, f"第 {doc.page} 页")
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm, title="岗位对比分析报告")

    def _style(size: float, color: str = "#333333", align: int = 0, space_after: float = 6) -> ParagraphStyle:
        """统一段落样式：中文字体 + 1.5 倍行距"""
        return ParagraphStyle(name=f"c{size}-{color}-{align}", fontName=font, fontSize=size,
                              leading=size * 1.5, textColor=colors.HexColor(color),
                              alignment=align, spaceAfter=space_after)

    body = _style(10.5)
    cell = _style(9, space_after=0)
    h2 = _style(14, _BLUE, space_after=8)
    story: list = []

    # ---------- 标题区 ----------
    story.append(Paragraph("岗位对比分析报告", _style(20, "#1a1a1a", align=1, space_after=8)))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    story.append(Paragraph(
        f"候选人：{escape(resume_name or '匿名')} ｜ 对比岗位数：{len(comparisons)} ｜ 生成时间：{now}",
        _style(10, "#888888", align=1)))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dddddd"),
                            spaceBefore=6, spaceAfter=12))

    # ---------- 匹配度排名表 ----------
    story.append(Paragraph("■ 匹配度排名", h2))
    rows: list = [["排名", "岗位", "公司", "总分", "技能", "学历", "经验"]]
    for index, comp in enumerate(comparisons, start=1):
        # 前三名用 ★ 标记（中文字体支持，emoji 会变方块）
        rank_text = f"★ {index}" if index <= 3 else str(index)
        rows.append([
            rank_text, Paragraph(escape(comp.job_title), cell), escape(comp.company),
            Paragraph(f'<font color="{_score_color(int(comp.total_score))}"><b>{comp.total_score:.0f}</b></font>', cell),
            f"{comp.skill_score:.0f}", f"{comp.edu_score:.0f}", f"{comp.exp_score:.0f}",
        ])
    ranking = Table(rows, colWidths=[content_w * p for p in (0.09, 0.31, 0.14, 0.12, 0.12, 0.11, 0.11)],
                    repeatRows=1)
    ranking.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f2f6")),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#eaf2ff")),  # 冠军行浅蓝高亮
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(ranking)
    story.append(Spacer(1, 12))

    # ---------- 各岗位缺口详情 ----------
    story.append(Paragraph("■ 各岗位缺口详情", h2))
    for index, comp in enumerate(comparisons, start=1):
        story.append(Paragraph(
            f"#{index} {escape(comp.job_title)} - {escape(comp.company)}（{comp.total_score:.0f}分）",
            _style(12, _BLUE)))
        if comp.top_gaps:
            gaps_text = "、".join(escape(g) for g in comp.top_gaps)
            story.append(Paragraph(f'<font color="{_RED}">● Top 缺口：</font>{gaps_text}', body))
        else:
            story.append(Paragraph(f'<font color="{_GREEN}">● 无明显缺口，匹配度很高</font>', body))
        story.append(Paragraph(escape(comp.gap_report.summary), _style(9.5, "#555555")))
        story.append(Spacer(1, 6))

    # ---------- 推荐结论（绿色卡片） ----------
    story.append(Paragraph("■ 推荐结论", h2))
    best = comparisons[0]
    rec = Paragraph(
        f"<b>最匹配岗位：{escape(best.job_title)} - {escape(best.company)}（{best.total_score:.0f}分）</b><br/>"
        "建议优先投递该岗位，同时针对缺口技能进行短期强化。", body)
    card = Table([[rec]], colWidths=[content_w])
    card.setStyle(TableStyle([
        ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(_GREEN)),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6ffed")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(card)
    story.append(Spacer(1, 12))
    story.append(Paragraph("本报告由 AI 求职体检系统自动生成", _style(8, "#888888", align=1)))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    from gap_analyzer import analyze_gap
    from matcher import calculate_match

    # Windows 控制台防中文/符号编码错误
    sys.stdout.reconfigure(encoding="utf-8")

    jobs_path = Path(__file__).parent / "data" / "jobs.json"
    with open(jobs_path, encoding="utf-8") as f:
        first_job = Job(**json.load(f)[0])

    # 故意缺 3 个硬性技能（LLM/LangChain/Prompt工程）的测试简历
    test_resume = Resume(
        name="张三", education="本科", major="计算机科学", years_of_experience=1,
        skills=["Python", "Git", "Docker"], projects=[], raw_text="测试简历",
    )
    result = calculate_match(test_resume, first_job)
    gap = analyze_gap(test_resume, first_job, result)

    # Markdown 控制台预览
    print(build_markdown_report(test_resume, first_job, result, gap))

    # PDF 保存到 output/ 并自动打开（Windows）
    pdf_bytes = build_pdf_report(test_resume, first_job, result, gap)
    out_dir = Path(__file__).parent / "output"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / "test_report.pdf"
    out_path.write_bytes(pdf_bytes)
    print(f"PDF 已生成：{out_path}")
    os.startfile(str(out_path))