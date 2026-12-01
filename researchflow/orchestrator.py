from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from agents import Runner
from agents.mcp import MCPServerStdio

from researchflow.agent_factory import (
    build_planner,
    build_researcher,
    build_reviewer,
    build_writer,
)
from researchflow.config import API_KEY, PROJECT_ROOT, SKILL_FILE, configure_agents_sdk
from researchflow.core import (
    append_run_log,
    create_run_output_dir,
    export_research_report,
    save_artifact,
)

from researchflow.schemas import ResearchPlan, ResearcherOutput, ReviewResult

ProgressCallback = Callable[[str], None]


@dataclass
class ResearchRunResult:
    output_dir: Path
    plan: ResearchPlan
    research: ResearcherOutput
    first_report: str
    first_review: ReviewResult
    final_report: str
    final_review: ReviewResult
    export_result: dict


def load_skill() -> str:
    return SKILL_FILE.read_text(encoding="utf-8")


def _emit(callback: ProgressCallback | None, message: str) -> None:
    if callback:
        callback(message)

# 接收研究主题、年份范围和论文数量，返回最终的研究结果，包括初稿、修改稿和评分
async def run_research(
    topic: str,
    year_from: int = 2023,
    year_to: int | None = None,
    paper_count: int = 6,
    on_progress: ProgressCallback | None = None,
) -> ResearchRunResult:
    topic = topic.strip()
    if not topic:
        raise ValueError("研究主题不能为空")
    if not API_KEY:
        raise RuntimeError("缺少 OPENAI_API_KEY，请复制 .env.example 为 .env 并填写 API Key")

    # 根据配置文件设置 Agents SDK，确保使用自定义的 OpenAI 客户端和 API 模式
    configure_agents_sdk()
    year_to = year_to or datetime.now().year
    paper_count = max(5, min(int(paper_count), 8))
    skill = load_skill()

    run_output_dir = create_run_output_dir(topic)
    _emit(on_progress, f"本次输出目录：{run_output_dir}")   

# ====================================================================
#       此处代码调用一个规划智能体 Planner agent
#       把传入的问题转化为可检索的研究计划，包括明确研究问题、检索词和关注维度
#       输出为 ResearchPlan 对象，保存为 research_plan.json
# ===============================================================
    _emit(on_progress, "1/6 Planner 正在生成研究问题和检索词……")
    # Runner.run是openai-agents库的执行入口，把input交给agent，让模型跑，
    planner_result = await Runner.run(
        # build_planner函数创建一个规划智能体，使用指定的技能(skill)和模型(MODEL)
        build_planner(skill),
        input=(
            f"研究主题：{topic}\n"
            f"论文年份范围：{year_from}—{year_to}\n"
            f"最终论文数量：{paper_count}"
        ),
        max_turns=4,
    )
    plan = planner_result.final_output
    if not isinstance(plan, ResearchPlan):
        plan = ResearchPlan.model_validate(plan)
    # 把第一个智能体的输出保存为 research_plan.json，方便后续使用或调试
    save_artifact(
        "research_plan",
        plan.model_dump(mode="json"),
        "research_plan.json",
        output_dir=run_output_dir,
    )


# ====================================================================
#       此处代码调用一个研究智能体 Researcher agent
#       调用 MCP 服务检索并整理真实论文，输出是 ResearcherOutput 对象
#       保存为 evidence_cards.json 和 selected_papers.json
# ====================================================================

    # MCPServerStdio 是openai-agent提供的一个构建本地MCP服务器的工具
    mcp_env = dict(os.environ)
    mcp_env["RESEARCHFLOW_OUTPUT_DIR"] = str(run_output_dir)
    server = MCPServerStdio(
        params={
            "command": sys.executable,
            "args": ["-m", "researchflow.mcp_server"],
            "cwd": str(PROJECT_ROOT),
            "env": mcp_env,
        },
        cache_tools_list=True,
        client_session_timeout_seconds=30,
        use_structured_content=True,
        max_retry_attempts=1,
    )

# 构建并执行智能体，根据输出得出输出，
    _emit(on_progress, "2/6 Researcher 正在调用 MCP 检索并整理真实论文……")
    async with server:
        researcher_result = await Runner.run(
            build_researcher(skill, server),
            input=(
                f"研究主题：{topic}\n"
                f"年份范围：{year_from}—{year_to}\n"
                f"目标论文数：{paper_count}\n"
                "研究计划如下：\n"
                f"{plan.model_dump_json(indent=2)}"
            ),
            max_turns=16,
        )
    research = researcher_result.final_output
    if not isinstance(research, ResearcherOutput):
        research = ResearcherOutput.model_validate(research)
    if len(research.selected_papers) < 3:
        raise RuntimeError("检索结果少于 3 篇。请换一个英文关键词更明确的研究主题，或先生成缓存。")

    save_artifact(
    "evidence_cards",
    [card.model_dump(mode="json") for card in research.evidence_cards],
    "evidence_cards.json",
    output_dir=run_output_dir,
    )
    save_artifact(
        "selected_papers",
        [paper.model_dump(mode="json") for paper in research.selected_papers],
        "selected_papers.json",
        output_dir=run_output_dir,
    )

    writer_input = {
        "topic": topic,
        "research_plan": plan.model_dump(mode="json"),
        "evidence_cards": [card.model_dump(mode="json") for card in research.evidence_cards],
    }
# ==================================================================================
#      此处代码调用一个写作智能体 Writer agent
#      根据研究计划和证据卡片生成初稿
# =================================================================================
    
    _emit(on_progress, "3/6 Writer 正在生成初步文献综述……")
    writer_result = await Runner.run(
        build_writer(skill),
        input=json.dumps(writer_input, ensure_ascii=False, indent=2),
        max_turns=6,
    )
    first_report = str(writer_result.final_output)


    # reviewer_input 包含允许引用的论文ID、证据卡片和初稿报告
    allowed_ids = [paper.paper_id for paper in research.selected_papers]
    reviewer_input = {
        "allowed_paper_ids": allowed_ids,
        "evidence_cards": [card.model_dump(mode="json") for card in research.evidence_cards],
        "report": first_report,
    }



    _emit(on_progress, "4/6 Reviewer 正在检查引用和过度推断……")

    # 初次生成初稿
    review_result = await Runner.run(
        build_reviewer(skill),
        input=json.dumps(reviewer_input, ensure_ascii=False, indent=2),
        max_turns=6,
    )
    first_review = review_result.final_output
    if not isinstance(first_review, ReviewResult):
        first_review = ReviewResult.model_validate(first_review)

    final_report = first_report
    final_review = first_review

#   对生成的初稿进行审核，如果不通过则修改
    if not first_review.passed or first_review.score < 80:
        _emit(on_progress, "5/6 初稿未达标，Writer 正在根据 Reviewer 意见修改一次……")
        revision_input = {
            "topic": topic,
            "evidence_cards": [card.model_dump(mode="json") for card in research.evidence_cards],
            "previous_report": first_report,
            "review": first_review.model_dump(mode="json"),
            "task": "只修复 Reviewer 指出的问题，保留合法引用，不添加新论文。输出完整修改后报告。",
        }
        # 再次调用 Writer agent 进行修改，生成最终报告
        revision_result = await Runner.run(
            build_writer(skill),
            input=json.dumps(revision_input, ensure_ascii=False, indent=2),
            max_turns=6,
        )
        final_report = str(revision_result.final_output)

        final_review_input = {
            "allowed_paper_ids": allowed_ids,
            "evidence_cards": [card.model_dump(mode="json") for card in research.evidence_cards],
            "report": final_report,
        }
        # 再次执行检查智能体，检查修改后的报告是否符合要求
        final_review_result = await Runner.run(
            build_reviewer(skill),
            input=json.dumps(final_review_input, ensure_ascii=False, indent=2),
            max_turns=6,
        )
        final_review = final_review_result.final_output
        if not isinstance(final_review, ReviewResult):
            final_review = ReviewResult.model_validate(final_review)
    else:
        _emit(on_progress, "5/6 初稿已达到质量阈值，无需修改。")

# 保存最终的评分
    save_artifact(
        "quality_report",
        final_review.model_dump(mode="json"),
        "quality_report.json",
        output_dir=run_output_dir,
    )

# =================================================================================
# 进入最终的导出阶段，导出最终生成的内容
# =================================================================================
    _emit(on_progress, "6/6 正在验证引用并导出报告……")
    export_result = export_research_report(
        report_markdown=final_report,
        evidence_cards=[
            card.model_dump(mode="json")
            for card in research.evidence_cards
        ],
        papers=[
            paper.model_dump(mode="json")
            for paper in research.selected_papers
        ],
        output_dir=run_output_dir,
    )

    append_run_log(
        {
            "topic": topic,
            "run_output_dir": str(run_output_dir),
            "queries": plan.queries,
            "selected_papers": len(research.selected_papers),
            "data_source": research.data_source,
            "first_review_score": first_review.score,
            "revision_triggered": final_report != first_report,
            "final_review_score": final_review.score,
            "output_files": [
                item["path"]
                for item in export_result["files"]
            ],
        }
    )

    return ResearchRunResult(
        output_dir=run_output_dir,
        plan=plan,
        research=research,
        first_report=first_report,
        first_review=first_review,
        final_report=final_report,
        final_review=final_review,
        export_result=export_result,
    )
