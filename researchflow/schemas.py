from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# 检索到的论文统一表示为这个内容
class Paper(BaseModel):
    paper_id: str | None = None
    source_id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    published: str
    year: int
    abstract: str
    url: str
    query: str | None = None
    relevance_score: float = 0.0

# 定义查询类，问题、关键字、领域
class ResearchPlan(BaseModel):
    research_question: str
    queries: list[str] = Field(min_length=2, max_length=4)
    focus_points: list[str] = Field(min_length=2, max_length=6)

# 证据卡片的内容
class EvidenceCard(BaseModel):
    paper_id: str
    title: str
    authors: list[str]
    year: int
    url: str
    research_problem: str
    method: str
    main_findings: list[str] = Field(min_length=1, max_length=4)
    limitations: list[str] = Field(min_length=1, max_length=4)
    relevance: str

# Reviewer的输出内容，包含查询使用情况、数据来源、选定的论文和证据卡片
class ResearcherOutput(BaseModel):
    queries_used: list[str]
    data_source: Literal["live", "cache", "mixed", "unknown"] = "unknown"
    selected_papers: list[Paper]
    evidence_cards: list[EvidenceCard]


class ReviewProblem(BaseModel):
    type: Literal[
        "invalid_citation",
        "unsupported_claim",
        "overgeneralization",
        "missing_section",
        "format_problem",
        "other",
    ]
    location: str
    explanation: str
    suggestion: str


class ReviewResult(BaseModel):
    score: int = Field(ge=0, le=100)
    passed: bool
    problems: list[ReviewProblem] = Field(default_factory=list)
    revision_instruction: str = ""


class RunSummary(BaseModel):
    topic: str
    queries: list[str]
    raw_papers: int
    selected_papers: int
    data_source: str
    first_review_score: int
    revision_triggered: bool
    final_review_score: int | None = None
    output_files: list[str] = Field(default_factory=list)
