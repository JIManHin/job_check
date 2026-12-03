# 开发计划

## 阶段一：数据契约（11/28）
- [ ] T1 schemas.py：定义 Resume / Job / MatchResult / GapReport
- [ ] T2 data/jobs.json：10 个岗位 JD
- [ ] T3 data/skill_dict.json：标准技能词表（120 个）

## 阶段二：核心链路（11/29-12/1，用 mock LLM）
- [ ] T4 resume_parser.py：PDF/文本 → 纯文本
- [ ] T5 resume_parser.py：纯文本 → Resume 对象（走 LLM）
- [ ] T6 skill_normalizer.py：技能名归一化
- [ ] T7 matcher.py：打分函数（确定性）
- [ ] T8 gap_analyzer.py：差距分级 🔴🟡🟢
- [ ] T9 roadmap.py：生成学习路径

## 阶段三：接真 API + UI（12/2-12/3）
- [ ] T10 llm_client.py：接真实大模型 API
- [ ] T11 app.py：上传 + 解析结果展示
- [ ] T12 app.py：雷达图 + 匹配度进度条
- [ ] T13 app.py：差距标签 + 学习路径

## 阶段四：交付物（12/4）
- [ ] T14 report.py：Markdown 计划书下载
- [ ] T15 eval.py：5 份简历批量评测表

## 阶段五：收尾（12/5-12/6）
- [ ] T16 录屏 Demo
- [ ] T17 项目文档
- [ ] T18 提交