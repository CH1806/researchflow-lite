from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from researchflow.core import (
    export_research_report as export_report_core,
    rank_papers as rank_papers_core,
    save_artifact as save_artifact_core,
    search_arxiv,
)

mcp = FastMCP(
    "ResearchFlow",
    instructions=(
        "检索和整理真实论文元数据。先 search_papers，再把结果合并后调用 rank_papers。"
        "不得编造论文。所有报告引用必须使用 rank_papers 分配的 paper_id。"
    ),
)


# 检索论文，默认从2023年开始，检索最多8条数据。
@mcp.tool(
    description=(
        "从 arXiv 检索真实论文元数据。网络失败时自动使用本地缓存。"
        "返回 title、authors、published、abstract、url 和 data_source。"
    )
)
def search_papers(
    query: str,
    year_from: int = 2023,
    year_to: int | None = None,
    max_results: int = 8,
) -> dict[str, Any]:
    return search_arxiv(
        query=query,
        year_from=year_from,
        year_to=year_to,
        max_results=max_results,
    )

# 对检索到的论文进行去重、排序、编号
@mcp.tool(
    description=(
        "对多个 search_papers 结果进行去重、相关性排序并分配 paper_001 格式的稳定 ID。"
        "topic 最好同时包含研究主题和英文检索词。"
    )
)
def rank_papers(
    topic: str,
    papers: list[dict[str, Any]],
    top_k: int = 8,
) -> dict[str, Any]:
    return rank_papers_core(topic=topic, papers=papers, top_k=top_k)


@mcp.tool(description="把 JSON、Markdown 或文本中间产物保存到 outputs 目录。")
def save_artifact(
    artifact_type: str,
    content: Any,
    output_name: str,
) -> dict[str, Any]:
    return save_artifact_core(artifact_type, content, output_name)


@mcp.tool(
    description=(
        "验证报告中的 paper_id 引用，并导出 review_report.md、evidence_table.md 和 papers.json。"
    )
)
def export_research_report(
    report_markdown: str,
    evidence_cards: list[dict[str, Any]],
    papers: list[dict[str, Any]],
) -> dict[str, Any]:
    return export_report_core(report_markdown, evidence_cards, papers)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
