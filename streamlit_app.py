from __future__ import annotations

import asyncio
from datetime import datetime

import streamlit as st

from researchflow.orchestrator import run_research

st.set_page_config(page_title="ResearchFlow Lite", page_icon="🔬", layout="wide")
st.title("🔬 ResearchFlow Lite")
st.caption("基于真实论文元数据的多智能体初步文献调研助手")

with st.sidebar:
    st.header("调研参数")
    topic = st.text_area(
        "研究主题",
        value="大语言模型多智能体系统中的协作与任务规划",
        height=100,
    )
    current_year = datetime.now().year
    year_from = st.number_input("起始年份", min_value=1991, max_value=current_year, value=2023)
    year_to = st.number_input(
        "结束年份",
        min_value=int(year_from),
        max_value=current_year,
        value=current_year,
    )
    paper_count = st.slider("最终论文数", min_value=5, max_value=8, value=6)
    start = st.button("开始调研", type="primary", use_container_width=True)

st.info(
    "本项目主要基于论文题目和摘要生成初步调研，不能替代对论文全文的阅读与核验。"
)

if start:
    progress_box = st.status("正在启动多智能体流程……", expanded=True)

    def on_progress(message: str) -> None:
        progress_box.write(message)

    try:
        result = asyncio.run(
            run_research(
                topic=topic,
                year_from=int(year_from),
                year_to=int(year_to),
                paper_count=paper_count,
                on_progress=on_progress,
            )
        )
        progress_box.update(label="调研完成", state="complete", expanded=False)
        st.success(f"本次调研结果已保存到：{result.output_dir}")

        metric1, metric2, metric3, metric4 = st.columns(4)
        metric1.metric("论文数量", len(result.research.selected_papers))
        metric2.metric("初稿评分", result.first_review.score)
        metric3.metric("最终评分", result.final_review.score)
        metric4.metric("数据来源", result.research.data_source)

        tab1, tab2, tab3, tab4 = st.tabs(
            ["研究计划", "论文与证据", "最终报告", "质量检查"]
        )

        with tab1:
            st.subheader(result.plan.research_question)
            st.write("**检索词**")
            for query in result.plan.queries:
                st.code(query)
            st.write("**关注点**")
            st.write(result.plan.focus_points)

        with tab2:
            for card in result.research.evidence_cards:
                with st.expander(f"{card.paper_id}｜{card.year}｜{card.title}"):
                    st.write("**作者：**", ", ".join(card.authors))
                    st.write("**研究问题：**", card.research_problem)
                    st.write("**方法：**", card.method)
                    st.write("**主要发现：**")
                    for finding in card.main_findings:
                        st.write("-", finding)
                    st.write("**局限性：**")
                    for limitation in card.limitations:
                        st.write("-", limitation)
                    st.link_button("打开论文页面", card.url)

        with tab3:
            st.markdown(result.final_report)
            st.download_button(
                "下载 Markdown 报告",
                data=result.final_report,
                file_name="review_report.md",
                mime="text/markdown",
            )

        with tab4:
            st.json(result.final_review.model_dump(mode="json"))
            st.write("**引用检查**")
            st.json(result.export_result["citation_check"])

    except Exception as exc:
        progress_box.update(label="执行失败", state="error", expanded=True)
        st.exception(exc)
else:
    st.subheader("工作流程")
    st.code(
        "Planner → Researcher(MCP检索/去重) → Writer → Reviewer → 修改一次 → 导出",
        language=None,
    )
