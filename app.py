# -*- coding: utf-8 -*-
# 启动方式：streamlit run app.py
"""app.py：AI 求职体检 —— Streamlit 单页应用（只做 UI 渲染，业务逻辑全部在后端模块）"""
import json
import re
import tempfile
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from comparator import JobComparison, compare_jobs
from config import has_llm
from gap_analyzer import analyze_gap_universal
from industry_config import IndustryRegistry
from matcher import match_hybrid
from report import build_comparison_markdown, build_comparison_pdf, build_markdown_report, build_pdf_report
from resume_parser import parse_resume
from schemas import GapReport, Job, MatchResult, Resume

PROJECT_ROOT = Path(__file__).parent

# ---------- 自定义样式：蓝色主色调 + 圆角卡片 + 红黄绿浅色背景 ----------
_CSS = """
<style>
.main-title {font-size: 2.2rem; font-weight: 800; color: #1f77ff; margin-bottom: 0.2rem;}
.sub-title {font-size: 1.05rem; color: #b0b0b0; margin-bottom: 1.2rem;}
.gap-card {border-radius: 10px; padding: 0.8rem 1rem; margin-bottom: 0.7rem;
           box-shadow: 0 1px 4px #000000; line-height: 1.6; color: #333333;}
/* 卡片是浅色底：内部文字强制深色，不受深色主题浅字影响 */
.gap-card * {color: #333333;}
.gap-card .gap-skill {color: #1a1a1a;}
.gap-critical {background: #fff1f0; border-left: 5px solid #e5484d;}
.gap-partial {background: #fffbe6; border-left: 5px solid #f5a623;}
.gap-ready {background: #f0fff4; border-left: 5px solid #30a46c;}
.gap-skill {font-weight: 700; font-size: 1.02rem;}
.skill-tag {display: inline-block; background: #eaf2ff; color: #1f77ff; border-radius: 12px;
            padding: 2px 10px; margin: 2px 3px; font-size: 0.85rem;}
/* ---------- 深色主题：侧边栏深底浅字，全部用明确色值 ---------- */
section[data-testid="stSidebar"] {background-color: #1e1e1e;}
/* 兜底：侧边栏所有文字浅白 */
section[data-testid="stSidebar"] * {color: #e8e8e8 !important;}
/* 主标题：纯白加粗 */
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] h4,
section[data-testid="stSidebar"] h5 {color: #ffffff !important; font-weight: 700 !important;}
/* 正文标签 */
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] .stMarkdown,
section[data-testid="stSidebar"] p {color: #e8e8e8 !important;}
/* 辅助小字：不低于 #b0b0b0 */
section[data-testid="stSidebar"] small,
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {color: #b0b0b0 !important;}
/* 文件上传组件：说明文字中浅灰，Upload 按钮白字深底 */
section[data-testid="stSidebar"] [data-testid="stFileUploader"] * {color: #b0b0b0 !important;}
section[data-testid="stSidebar"] [data-testid="stFileUploader"] button,
section[data-testid="stSidebar"] [data-testid="stFileUploader"] button * {
    color: #ffffff !important; background-color: #2d2d2d !important; border: 1px solid #444444 !important;
}
section[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
    background-color: #262626 !important; border: 1px dashed #555555 !important;
}
/* 下拉框：选中值白字深底 */
section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"],
section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] div {
    color: #ffffff !important; background-color: #2d2d2d !important;
}
/* 下拉展开选项：弹层挂在侧边栏外部，必须用全局选择器 */
div[data-baseweb="popover"] ul[data-baseweb="menu"],
div[data-baseweb="menu"] {background-color: #2d2d2d !important;}
div[data-baseweb="popover"] li,
div[data-baseweb="popover"] li * {color: #e8e8e8 !important;}
div[data-baseweb="popover"] li:hover {background-color: #3a3a3a !important;}
/* 展开器：标题纯白，内容浅白，深底边框 */
section[data-testid="stSidebar"] [data-testid="stExpander"] {
    background-color: #262626 !important; border: 1px solid #3a3a3a !important;
}
section[data-testid="stSidebar"] [data-testid="stExpander"] summary,
section[data-testid="stSidebar"] [data-testid="stExpander"] summary * {color: #ffffff !important;}
/* 主按钮：蓝底白字（含内部文字节点） */
section[data-testid="stSidebar"] button[kind="primary"],
section[data-testid="stSidebar"] button[kind="primary"] *,
section[data-testid="stSidebar"] [data-testid="stBaseButton-primary"],
section[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] * {
    color: #ffffff !important; background-color: #1f77ff !important;
}
/* 次级按钮：深底白字 */
section[data-testid="stSidebar"] button[kind="secondary"],
section[data-testid="stSidebar"] button[kind="secondary"] *,
section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"],
section[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] * {
    color: #ffffff !important; background-color: #2d2d2d !important; border: 1px solid #444444 !important;
}
/* 禁用按钮：#999 灰字，不再更暗 */
section[data-testid="stSidebar"] button:disabled,
section[data-testid="stSidebar"] button:disabled * {
    color: #999999 !important; background-color: #262626 !important;
}
/* 技能标签：深底亮蓝，深色主题下清晰 */
section[data-testid="stSidebar"] .skill-tag {color: #7ab3ff !important; background-color: #233a5e !important;}
</style>
"""


@st.cache_resource
def load_jobs() -> list[Job]:
    """岗位库只读一次文件；损坏/缺失时返回空列表由页面提示"""
    jobs_path = PROJECT_ROOT / "data" / "jobs.json"
    try:
        with open(jobs_path, encoding="utf-8") as f:
            return [Job(**item) for item in json.load(f)]
    except (OSError, ValueError, TypeError):
        return []


@st.cache_data(show_spinner=False)
def parse_resume_cached(file_bytes: bytes, suffix: str) -> Resume:
    """相同文件内容不重复解析：落临时文件后走 resume_parser 主入口"""
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        tmp.write(file_bytes)
        tmp.close()
        return parse_resume(tmp.name)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


@st.cache_data(show_spinner=False)
def compute_report(resume: Resume, job: Job, industry_code: str = "AI",
                   use_llm: bool = True) -> tuple[MatchResult, GapReport]:
    """混合匹配 + 通用缺口分析缓存：同简历同岗位同行业同开关不重复计算"""
    result = match_hybrid(resume, job, industry_code=industry_code, use_llm=use_llm)
    return result, analyze_gap_universal(resume, job, result, industry_code=industry_code)


@st.cache_data(show_spinner=False)
def compute_comparison(resume: Resume, jobs: list[Job]) -> list[JobComparison]:
    """多岗位对比缓存：同一简历同一组岗位不重复计算"""
    return compare_jobs(resume, jobs)


def dimension_scores(resume: Resume, job: Job, result: MatchResult) -> dict[str, float]:
    """从 MatchResult 现有字段推导三个维度的展示分（不改后端模块）。

    技能分 = 命中率×100；学历/经验分从 details 文案提取数字，
    提取失败时按 risk_flags 兜底（无风险=100，有风险=60 保守值）。
    """
    if not job.required_skills:
        skill = 100.0
    elif not resume.skills:
        skill = 0.0
    else:
        skill = len(result.matched_skills) / len(job.required_skills) * 100

    def _parse(detail_key: str, flag_word: str) -> float:
        match = re.search(r"分(\d+)", result.details.get(detail_key, ""))
        if match:
            return float(match.group(1))
        return 60.0 if any(flag_word in f for f in result.risk_flags) else 100.0

    return {"技能": skill, "学历": _parse("edu_detail", "学历"), "经验": _parse("exp_detail", "经验")}


def score_color(score: int) -> str:
    """分数对应颜色：≥80 绿 / 60-79 橙 / <60 红"""
    return "#30a46c" if score >= 80 else ("#f5a623" if score >= 60 else "#e5484d")


def render_radar(scores: dict[str, float]) -> go.Figure:
    """plotly 雷达图：直观展示三维短板"""
    labels = list(scores.keys())
    values = list(scores.values())
    fig = go.Figure(go.Scatterpolar(
        r=values + values[:1], theta=labels + labels[:1],
        fill="toself", line_color="#1f77ff", fillcolor="rgba(31,119,255,0.25)",
    ))
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=False, height=320, margin=dict(l=60, r=60, t=30, b=30),
    )
    return fig


def render_comparison(resume: Resume | None, comparisons: list[JobComparison] | None) -> None:
    """多岗位对比视图：排名卡片 + 分组柱状图 + 缺口对比 + 推荐结论 + 下载（深色主题适配）"""
    st.title("📊 岗位对比分析")
    if not comparisons:
        st.info("👈 在左侧选择 2-5 个岗位并点击「开始匹配分析」，这里会展示对比结果")
        return

    # 1. 排名卡片（前三名奖牌）
    st.subheader("🏆 匹配度排名")
    cols = st.columns(min(len(comparisons), 5))
    for index, (comp, col) in enumerate(zip(comparisons, cols)):
        medal = ["🥇", "🥈", "🥉"][index] if index < 3 else f"#{index + 1}"
        with col:
            st.metric(label=f"{medal} {comp.job_title}", value=f"{comp.total_score:.0f} 分",
                      delta=comp.company, delta_color="off")
    st.divider()

    # 2. 四维分组柱状图（深色底浅字，hover 显示数值；不引入 pandas）
    st.subheader("📈 各维度得分对比")
    labels = [f"{c.job_title}<br>({c.company})" for c in comparisons]
    fig = go.Figure()
    for name, attr, color in (("总分", "total_score", "#1f77ff"), ("技能", "skill_score", "#ff7f0e"),
                              ("学历", "edu_score", "#2ca02c"), ("经验", "exp_score", "#d62728")):
        fig.add_trace(go.Bar(
            x=labels, y=[getattr(c, attr) for c in comparisons], name=name, marker_color=color,
            hovertemplate="%{x}<br>" + name + "：%{y:.0f} 分<extra></extra>",
        ))
    fig.update_layout(
        barmode="group", title="各岗位多维度得分对比", yaxis_title="得分", height=400,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        paper_bgcolor="#1e1e1e", plot_bgcolor="#1e1e1e",
        font=dict(family="Microsoft YaHei, SimHei, sans-serif", size=13, color="#e8e8e8"),
        yaxis=dict(range=[0, 105], gridcolor="#3a3a3a"), xaxis=dict(gridcolor="#3a3a3a"),
    )
    st.plotly_chart(fig, width="stretch")
    st.divider()

    # 3. 缺口对比（可展开）
    st.subheader("🔍 核心缺口对比")
    for comp in comparisons:
        with st.expander(f"{comp.job_title} - {comp.company}（{comp.total_score:.0f}分）"):
            if comp.top_gaps:
                st.write("**Top 缺口技能**：")
                for gap in comp.top_gaps:
                    st.write(f"- 🔴 {gap}")
            else:
                st.write("✅ 无明显缺口，匹配度很高！")
            st.write(f"**总结**：{comp.gap_report.summary}")
    st.divider()

    # 4. 推荐结论
    st.subheader("💡 推荐结论")
    best = comparisons[0]
    gaps_text = "、".join(best.top_gaps[:2]) if best.top_gaps else "无"
    st.success(
        f"**最匹配岗位**：{best.job_title} - {best.company}（{best.total_score:.0f}分）\n\n"
        f"**建议**：优先投递该岗位，同时针对缺口技能（{gaps_text}）进行短期强化。"
    )

    # 5. 下载对比报告（Markdown + PDF 并排，PDF 失败降级提示）
    col_md, col_pdf = st.columns(2)
    with col_md:
        st.download_button(
            label="📥 下载对比报告（Markdown）",
            data=build_comparison_markdown(comparisons),
            file_name=f"岗位对比报告_{resume.name if resume else '匿名'}.md",
            mime="text/markdown",
        )
    with col_pdf:
        try:
            pdf_bytes = build_comparison_pdf(comparisons, resume.name if resume else "")
            st.download_button(
                label="📄 下载对比报告（PDF）",
                data=pdf_bytes,
                file_name=f"岗位对比报告_{resume.name if resume else '匿名'}.pdf",
                mime="application/pdf",
            )
        except Exception as exc:
            st.warning(f"PDF 生成失败：{exc}，请改用 Markdown 格式下载")


def main() -> None:
    """页面主流程：侧边栏输入 → 单岗位三 Tab / 多岗位对比视图"""
    st.set_page_config(page_title="AI 求职体检", page_icon="🩺", layout="wide")
    st.markdown(_CSS, unsafe_allow_html=True)
    st.markdown('<div class="main-title">🩺 AI 求职体检</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">上传简历，一键诊断你与目标岗位的差距</div>', unsafe_allow_html=True)

    # ---------- 侧边栏：输入区 ----------
    with st.sidebar:
        st.header("① 上传简历")
        api_ready = has_llm()  # secrets（云端）或环境变量（本地）任一配置即可
        if not api_ready:
            st.warning("请先配置 LLM_API_KEY（Streamlit secrets 或环境变量）")
        uploaded = st.file_uploader("支持 PDF / Word / TXT", type=["pdf", "docx", "txt"])
        if uploaded is not None:
            sig = (uploaded.name, uploaded.size)
            # 换新文件时清空旧的解析与匹配结果，避免展示过期数据
            if st.session_state.get("upload_sig") != sig:
                st.session_state.upload_sig = sig
                for key in ("resume", "match_result", "gap_report", "comparisons"):
                    st.session_state.pop(key, None)
            st.caption(f"📄 {uploaded.name}（{uploaded.size / 1024:.1f} KB）")
            if st.button("📝 解析简历", disabled=not api_ready, width="stretch"):
                try:
                    with st.spinner("正在解析简历..."):
                        resume_obj = parse_resume_cached(uploaded.getvalue(), Path(uploaded.name).suffix.lower())
                    if not resume_obj.name and not resume_obj.skills:
                        # 解析器失败时返回空 Resume：这里转成用户可见的错误提示
                        st.error("简历解析失败，请检查文件格式或稍后重试")
                    else:
                        st.session_state.resume = resume_obj
                        st.session_state.pop("match_result", None)
                        st.session_state.pop("gap_report", None)
                        st.session_state.pop("comparisons", None)
                except ValueError as exc:
                    st.error(f"简历解析失败：{exc}")
                except Exception:
                    st.error("简历解析失败，请检查文件格式或稍后重试")

        resume: Resume | None = st.session_state.get("resume")
        if resume is not None:
            st.success("✅ 简历已解析")
            st.markdown(
                f"**{resume.name or '未识别姓名'}** ｜ {resume.education or '学历未知'} ｜ {resume.years_of_experience:g} 年经验"
            )
            if resume.skills:
                tags = "".join(f'<span class="skill-tag">{s}</span>' for s in resume.skills)
                st.markdown(tags, unsafe_allow_html=True)

        st.header("② 选择行业与岗位")
        jobs = load_jobs()
        # 行业下拉框：从配置中心动态读取，新增行业零代码改动
        registry = IndustryRegistry()
        industry_options = {f"{cfg.icon} {cfg.display_name}": cfg.code for cfg in registry.list_all()}
        industry_label = st.selectbox("目标行业", options=list(industry_options.keys()))
        selected_industry = industry_options[industry_label]
        industry_cfg = registry.get(selected_industry)
        # 切换行业时清空旧分析结果，避免展示跨行业过期数据
        if st.session_state.get("industry_code") != selected_industry:
            st.session_state.industry_code = selected_industry
            for key in ("match_result", "gap_report", "comparisons"):
                st.session_state.pop(key, None)
        with st.expander("ℹ️ 行业概况"):
            st.write(industry_cfg.description)
            st.write(f"**技能维度**：{'、'.join(industry_cfg.skill_categories)}")
            st.write(f"**评估权重**：技能 {industry_cfg.skill_weight:.0%} / 学历 {industry_cfg.edu_weight:.0%} / 经验 {industry_cfg.exp_weight:.0%}")
            if industry_cfg.license_required:
                st.warning(f"⚠️ 本行业为持证上岗行业，必备证书：{'、'.join(industry_cfg.license_names)}")
            if industry_cfg.certifications:
                st.write(f"**常见证书**：{'、'.join(industry_cfg.certifications)}")

        # 岗位列表按行业动态过滤
        industry_jobs = [j for j in jobs if j.industry == selected_industry]
        selected_job_objs: list[Job] = []
        if not jobs:
            st.error("岗位库为空，请检查 data/jobs.json")
        elif not industry_jobs:
            st.warning("该行业暂无岗位，可在下方数据管理抓取或换个行业")
        else:
            # 多选：1 个走单岗位体检，2-5 个进入对比模式
            options = [f"{j.title} - {j.company or j.company_type}" for j in industry_jobs]
            selected_labels = st.multiselect("选择岗位（可多选对比，最多 5 个）", options, default=[options[0]])
            if len(selected_labels) > 5:
                st.warning("最多同时对比 5 个岗位，已取前 5 个")
                selected_labels = selected_labels[:5]
            selected_job_objs = [j for j in industry_jobs if f"{j.title} - {j.company or j.company_type}" in selected_labels]
            if selected_job_objs:
                with st.expander("岗位详情"):
                    for job in selected_job_objs:
                        st.write(f"**{job.title}**（{job.company_type}）")
                        st.write(f"必需技能：{'、'.join(job.required_skills)}")
                        st.write(f"最低学历：{job.min_education} ｜ 最低经验：{job.min_experience:g} 年")
                        # 爬虫扩展字段：有值才展示，手工岗位显示"手工录入"
                        if job.company:
                            st.write(f"公司：{job.company}")
                        if job.location or job.salary:
                            st.write(f"地点：{job.location or '未知'} ｜ 薪资：{job.salary or '面议'}")
                        st.write(f"数据来源：{'手工录入' if job.source == 'manual' else job.source}")
                        if job.crawled_at:
                            st.write(f"抓取时间：{job.crawled_at}")
                        st.caption(job.description)
        # 单岗位模式沿用原变量；多选时置 None，由对比视图接管
        selected_job: Job | None = selected_job_objs[0] if len(selected_job_objs) == 1 else None

        st.header("③ 开始分析")
        use_llm = st.toggle("🧠 启用 AI 深度分析（更准确，但较慢）", value=True)
        can_analyze = resume is not None and bool(selected_job_objs)
        if not can_analyze:
            st.caption("请先解析简历并选择岗位")
        if st.button("🔍 开始匹配分析", type="primary", disabled=not can_analyze, width="stretch"):
            try:
                with st.spinner("正在分析匹配度..."):
                    if len(selected_job_objs) == 1:
                        # 单岗位：混合匹配（关键词 + 行业权重 + 可选语义层）
                        result_obj, report_obj = compute_report(resume, selected_job_objs[0], selected_industry, use_llm)
                        st.session_state.match_result = result_obj
                        st.session_state.gap_report = report_obj
                        st.session_state.pop("comparisons", None)
                    else:
                        # 多岗位：对比模式
                        st.session_state.comparisons = compute_comparison(resume, selected_job_objs)
                        st.session_state.pop("match_result", None)
                        st.session_state.pop("gap_report", None)
            except Exception:
                st.error("分析失败，请稍后重试")

        # ---------- 数据管理：岗位库状态 + 手动抓取 ----------
        with st.expander("🔧 数据管理"):
            st.caption(f"当前岗位库：{len(jobs)} 个岗位")
            crawled_times = [j.crawled_at for j in jobs if j.crawled_at]
            if crawled_times:
                st.caption(f"最后抓取时间：{max(crawled_times)}")
            keyword = st.text_input("抓取关键词", value="AI工程师")
            if st.button("🕷️ 抓取新岗位"):
                scraped = False
                with st.spinner("正在抓取，请稍候..."):
                    try:
                        from scraper import scrape_and_update

                        count = scrape_and_update(keyword)
                        load_jobs.clear()  # 清岗位库缓存，rerun 后重新读取
                        st.session_state.scrape_msg = f"成功新增 {count} 个岗位！"
                        scraped = True
                    except Exception as exc:
                        st.error(f"抓取失败：{exc}")
                if scraped:
                    st.rerun()
            if st.session_state.get("scrape_msg"):
                st.success(st.session_state.pop("scrape_msg"))

    # ---------- 主区域：多选走对比视图，单选保持原三 Tab ----------
    if len(selected_job_objs) >= 2:
        render_comparison(resume, st.session_state.get("comparisons"))
        return

    tab1, tab2, tab3 = st.tabs(["📊 匹配概览", "🎯 差距分析", "📅 学习计划"])
    result: MatchResult | None = st.session_state.get("match_result")
    report: GapReport | None = st.session_state.get("gap_report")

    with tab1:
        if result is None or report is None or resume is None or selected_job is None:
            st.info("👈 在左侧上传简历并点击「开始匹配分析」，这里会展示匹配概览")
        else:
            color = score_color(result.match_score)
            st.markdown(f"<style>[data-testid='stMetricValue'] {{color: {color};}}</style>", unsafe_allow_html=True)
            left, right = st.columns([1, 2])
            # 混合匹配自带显式维度分；旧关键词结果回退到推导逻辑
            if result.edu_score > 0:
                scores = {"技能": result.skill_score, "学历": result.edu_score, "经验": result.exp_score}
            else:
                scores = dimension_scores(resume, selected_job, result)
            with left:
                st.metric("总体匹配度", f"{result.match_score} 分")
                cols = st.columns(3)
                for col, (name, value) in zip(cols, scores.items()):
                    col.metric(f"{name}分", f"{value:.0f}")
                st.progress(result.match_score / 100)
                for flag in result.risk_flags:
                    st.warning(f"⚠️ {flag}")
            with right:
                st.plotly_chart(render_radar(scores), width="stretch")
            st.info(f"📋 {report.summary}")
            # 语义匹配附加信息：总评 / 证书核查 / 匹配理由
            if result.semantic_result:
                sem = result.semantic_result
                if sem.get("overall_comment"):
                    st.markdown(f"**🧠 深度分析**：{sem['overall_comment']}")
                cert = sem.get("certification_check", {})
                if cert.get("required"):
                    held = "、".join(cert.get("held", [])) or "无"
                    missing = "、".join(cert.get("missing", [])) or "无"
                    if cert.get("is_blocking") and cert.get("missing"):
                        st.error(f"📜 证书核查（持证上岗）：已持有 {held} ｜ 缺失 {missing}")
                    else:
                        st.info(f"📜 证书核查：已持有 {held} ｜ 缺失 {missing}")
                if sem.get("matched_skills"):
                    with st.expander("🧠 语义匹配理由"):
                        for item in sem["matched_skills"]:
                            st.write(f"- **{item.get('candidate_skill', '')}** ↔ {item.get('job_requirement', '')}"
                                     f"（相关度 {item.get('relevance', 0):.0%}）：{item.get('reason', '')}")

    with tab2:
        if report is None:
            st.info("完成分析后，这里会展示红 / 黄 / 绿三档差距卡片")
        else:
            styles = {
                "critical": ("🔴 硬缺口", "gap-critical"),
                "partial": ("🟡 加分项", "gap-partial"),
                "ready": ("🟢 已具备", "gap-ready"),
            }
            for level, (title, css) in styles.items():
                items = [g for g in report.gaps if g.level == level]
                if not items:
                    continue
                st.subheader(title)
                for gap in items:
                    st.markdown(
                        f'<div class="gap-card {css}"><span class="gap-skill">{gap.skill}</span><br>{gap.reason}</div>',
                        unsafe_allow_html=True,
                    )

    with tab3:
        if report is None or result is None or resume is None or selected_job is None:
            st.info("完成分析后，这里会展示可执行的学习计划")
        else:
            if report.learning_plan:
                rows = [
                    {"技能": i.skill, "具体行动": i.action, "学习资源": i.resource, "预计周数": i.weeks}
                    for i in report.learning_plan
                ]
                st.dataframe(rows, width="stretch", hide_index=True)
                total = sum(i.weeks for i in report.learning_plan)
                st.markdown(f"**预计总耗时：{total} 周**（红色缺口优先，先做快的快速见效）")
            else:
                st.success("🎉 技能要求已全部覆盖，无需额外学习计划")
            st.info(f"📋 {report.summary}")
            # 两个下载按钮并排：Markdown 始终可用，PDF 失败时降级提示
            col_md, col_pdf = st.columns(2)
            with col_md:
                st.download_button(
                    label="📥 下载 Markdown 报告",
                    data=build_markdown_report(resume, selected_job, result, report),
                    file_name=f"求职体检报告_{resume.name or '匿名'}.md",
                    mime="text/markdown",
                )
            with col_pdf:
                try:
                    pdf_bytes = build_pdf_report(resume, selected_job, result, report)
                    st.download_button(
                        label="📄 下载 PDF 报告",
                        data=pdf_bytes,
                        file_name=f"求职体检报告_{resume.name or '匿名'}.pdf",
                        mime="application/pdf",
                    )
                except Exception as exc:
                    st.warning(f"PDF 生成失败：{exc}，请改用 Markdown 格式下载")


if __name__ == "__main__":
    main()