from __future__ import annotations

import json
from pathlib import Path

import pytest

from researchflow import core
from researchflow.schemas import EvidenceCard


def sample_paper(source_id: str, title: str, year: int, abstract: str) -> dict:
    return {
        "source_id": source_id,
        "title": title,
        "authors": ["Alice", "Bob"],
        "published": f"{year}-01-01T00:00:00Z",
        "year": year,
        "abstract": abstract,
        "url": f"https://arxiv.org/abs/{source_id.split(':')[-1]}",
        "query": "multi agent planning",
    }


def test_normalize_title_removes_punctuation() -> None:
    assert core.normalize_title(" Multi-Agent: Planning! ") == "multiagentplanning"


def test_rank_papers_deduplicates_and_assigns_ids() -> None:
    papers = [
        sample_paper("arxiv:1", "Multi-Agent Planning", 2025, "Agent planning collaboration"),
        sample_paper("arxiv:1", "Multi-Agent Planning", 2025, "Agent planning collaboration"),
        sample_paper("arxiv:2", "Coordination for LLM Agents", 2024, "Multi agent coordination"),
    ]
    result = core.rank_papers("multi agent planning coordination", papers, top_k=8)
    assert result["raw_count"] == 3
    assert result["deduplicated_count"] == 2
    assert [paper["paper_id"] for paper in result["papers"]] == ["paper_001", "paper_002"]


def test_rank_empty_input() -> None:
    assert core.rank_papers("topic", [], top_k=5)["papers"] == []


def test_save_artifact_rejects_unsupported_suffix() -> None:
    with pytest.raises(ValueError):
        core.save_artifact("bad", "x", "bad.exe")


def test_validate_report_detects_invalid_citation() -> None:
    ranked = core.rank_papers(
        "multi agent",
        [sample_paper("arxiv:1", "Multi Agent", 2025, "multi agent")],
        top_k=1,
    )
    papers = [core.Paper.model_validate(item) for item in ranked["papers"]]
    result = core.validate_report_citations("正确 [paper_001] 错误 [paper_999]", papers)
    assert result["valid"] is False
    assert result["invalid_ids"] == ["paper_999"]


def test_build_evidence_markdown() -> None:
    card = EvidenceCard(
        paper_id="paper_001",
        title="Example",
        authors=["Alice"],
        year=2025,
        url="https://example.com",
        research_problem="问题",
        method="方法",
        main_findings=["发现"],
        limitations=["限制"],
        relevance="相关",
    )
    markdown = core.build_evidence_markdown([card])
    assert "paper_001" in markdown
    assert "Example" in markdown


def test_export_adds_abstract_level_limitation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(core, "OUTPUT_DIR", tmp_path)
    ranked = core.rank_papers(
        "multi agent",
        [sample_paper("arxiv:1", "Multi Agent", 2025, "multi agent")],
        top_k=1,
    )
    paper = ranked["papers"][0]
    card = {
        "paper_id": "paper_001",
        "title": paper["title"],
        "authors": paper["authors"],
        "year": paper["year"],
        "url": paper["url"],
        "research_problem": "问题",
        "method": "摘要未明确说明",
        "main_findings": ["发现"],
        "limitations": ["需要全文复核"],
        "relevance": "相关",
    }
    result = core.export_research_report("# 报告\n\n证据 [paper_001]", [card], [paper])
    report = (tmp_path / "review_report.md").read_text(encoding="utf-8")
    assert "基于论文题目和摘要" in report
    assert result["citation_check"]["valid"] is True
