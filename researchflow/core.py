from __future__ import annotations

import hashlib
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import certifi

from researchflow.config import CACHE_FILE, OUTPUT_DIR
from researchflow.schemas import EvidenceCard, Paper

ATOM = {"atom": "http://www.w3.org/2005/Atom"}
USER_AGENT = "ResearchFlow-Lite/0.1 (student project; contact: student@example.com)"
_LAST_ARXIV_REQUEST_AT = 0.0


def _collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def normalize_title(title: str) -> str:
    text = _collapse_whitespace(title).lower()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", text)


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}|[\u4e00-\u9fff]{2,}", text.lower())
    stopwords = {
        "the", "and", "for", "with", "from", "that", "this", "using", "based",
        "large", "language", "model", "models", "study", "paper", "towards",
    }
    return [word for word in words if word not in stopwords]


def _paper_from_entry(entry: ET.Element, query: str) -> Paper:
    raw_id = _collapse_whitespace(entry.findtext("atom:id", default="", namespaces=ATOM))
    source_id = raw_id.rstrip("/").split("/")[-1]
    source_id = source_id.split("v")[0] if re.search(r"v\d+$", source_id) else source_id
    title = _collapse_whitespace(entry.findtext("atom:title", default="", namespaces=ATOM))
    abstract = _collapse_whitespace(entry.findtext("atom:summary", default="", namespaces=ATOM))
    published = _collapse_whitespace(entry.findtext("atom:published", default="", namespaces=ATOM))
    authors = [
        _collapse_whitespace(author.findtext("atom:name", default="", namespaces=ATOM))
        for author in entry.findall("atom:author", ATOM)
    ]
    authors = [author for author in authors if author]
    url = raw_id
    for link in entry.findall("atom:link", ATOM):
        if link.attrib.get("rel") == "alternate" and link.attrib.get("href"):
            url = link.attrib["href"]
            break
    year = int(published[:4]) if published[:4].isdigit() else 0
    return Paper(
        source_id=f"arxiv:{source_id}",
        title=title,
        authors=authors,
        published=published,
        year=year,
        abstract=abstract,
        url=url,
        query=query,
    )


def _read_cache() -> list[Paper]:
    if not CACHE_FILE.exists():
        return []
    try:
        raw = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        items = raw.get("papers", raw) if isinstance(raw, dict) else raw
        return [Paper.model_validate(item) for item in items]
    except (json.JSONDecodeError, ValueError, OSError):
        return []


def _write_cache(papers: Iterable[Paper]) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    merged: dict[str, Paper] = {}
    for paper in [*_read_cache(), *papers]:
        merged[paper.source_id] = paper
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "papers": [paper.model_dump(mode="json") for paper in merged.values()],
    }
    CACHE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def search_arxiv(
    query: str,
    year_from: int = 2023,
    year_to: int | None = None,
    max_results: int = 8,
    timeout_seconds: int = 20,
) -> dict[str, Any]:
    """Search arXiv and fall back to the local cache if the network request fails."""
    query = _collapse_whitespace(query)
    if not query:
        raise ValueError("query 不能为空")
    if not 1991 <= year_from <= 2100:
        raise ValueError("year_from 必须在 1991 到 2100 之间")
    year_to = year_to or datetime.now().year
    if year_to < year_from:
        raise ValueError("year_to 不能小于 year_from")
    max_results = max(1, min(int(max_results), 20))

    search_terms = tokenize(query)[:5]
    if not search_terms:
        search_terms = [query]
    arxiv_query = " AND ".join(f"all:{term}" for term in search_terms)
    params = urllib.parse.urlencode(
        {
            "search_query": arxiv_query,
            "start": 0,
            "max_results": max_results * 2,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
    )
    url = f"https://export.arxiv.org/api/query?{params}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        global _LAST_ARXIV_REQUEST_AT
        wait_seconds = 3.1 - (time.monotonic() - _LAST_ARXIV_REQUEST_AT)
        if wait_seconds > 0:
            time.sleep(wait_seconds)
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(request, timeout=timeout_seconds, context=ssl_context) as response:
            _LAST_ARXIV_REQUEST_AT = time.monotonic()
            data = response.read()
        root = ET.fromstring(data)
        papers = [_paper_from_entry(entry, query) for entry in root.findall("atom:entry", ATOM)]
        papers = [paper for paper in papers if year_from <= paper.year <= year_to]
        papers = papers[:max_results]
        if papers:
            _write_cache(papers)
            return {
                "query": query,
                "data_source": "live",
                "papers": [paper.model_dump(mode="json") for paper in papers],
                "error": None,
            }
        error = "arXiv 返回结果为空，已尝试使用本地缓存"
    except (urllib.error.URLError, TimeoutError, ET.ParseError, OSError) as exc:
        error = f"arXiv 请求失败：{type(exc).__name__}: {exc}"

    cached = _read_cache()
    query_tokens = set(tokenize(query))
    filtered: list[tuple[int, Paper]] = []
    for paper in cached:
        if not (year_from <= paper.year <= year_to):
            continue
        paper_tokens = set(tokenize(f"{paper.title} {paper.abstract}"))
        overlap = len(query_tokens & paper_tokens)
        if overlap or not query_tokens:
            filtered.append((overlap, paper))
    filtered.sort(key=lambda item: (item[0], item[1].year), reverse=True)
    fallback = [paper for _, paper in filtered[:max_results]]
    return {
        "query": query,
        "data_source": "cache",
        "papers": [paper.model_dump(mode="json") for paper in fallback],
        "error": error,
    }


def rank_papers(topic: str, papers: list[dict[str, Any]], top_k: int = 8) -> dict[str, Any]:
    """Deduplicate and rank paper metadata with deterministic keyword scoring."""
    if not papers:
        return {"raw_count": 0, "deduplicated_count": 0, "papers": []}
    top_k = max(1, min(int(top_k), 20))
    parsed = [Paper.model_validate(item) for item in papers]

    unique: dict[str, Paper] = {}
    seen_titles: set[str] = set()
    for paper in parsed:
        key = paper.source_id.strip().lower()
        title_key = normalize_title(paper.title)
        if key in unique or title_key in seen_titles:
            continue
        unique[key] = paper
        seen_titles.add(title_key)

    topic_tokens = tokenize(topic)
    topic_counter = Counter(topic_tokens)
    current_year = datetime.now().year

    def score(paper: Paper) -> float:
        title_counter = Counter(tokenize(paper.title))
        abstract_counter = Counter(tokenize(paper.abstract))
        title_overlap = sum((topic_counter & title_counter).values())
        abstract_overlap = sum((topic_counter & abstract_counter).values())
        denominator = max(1, len(set(topic_tokens)))
        title_score = min(1.0, title_overlap / denominator)
        abstract_score = min(1.0, abstract_overlap / denominator)
        freshness = max(0.0, 1.0 - max(0, current_year - paper.year) / 10)
        return round(title_score * 0.6 + abstract_score * 0.3 + freshness * 0.1, 4)

    ranked = list(unique.values())
    for paper in ranked:
        paper.relevance_score = score(paper)
    ranked.sort(key=lambda paper: (paper.relevance_score, paper.year), reverse=True)
    selected = ranked[:top_k]
    for index, paper in enumerate(selected, start=1):
        paper.paper_id = f"paper_{index:03d}"

    return {
        "raw_count": len(parsed),
        "deduplicated_count": len(ranked),
        "papers": [paper.model_dump(mode="json") for paper in selected],
    }

def create_run_output_dir(topic: str) -> Path:
    """为每次调研创建独立输出目录，避免覆盖以前的结果。"""
    topic_slug = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", topic)
    topic_slug = re.sub(r"\s+", "_", topic_slug).strip(" ._")

    if not topic_slug:
        topic_slug = "research"

    # 避免 Windows 路径过长。
    topic_slug = topic_slug[:50]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    run_dir = OUTPUT_DIR / f"{timestamp}_{topic_slug}"
    run_dir.mkdir(parents=True, exist_ok=False)

    return run_dir


def _safe_output_path(
    filename: str,
    output_dir: Path | None = None,
) -> Path:
    """生成安全输出路径，并确保目标目录位于 outputs 根目录内。"""
    filename = Path(filename).name

    if not filename or filename in {".", ".."}:
        raise ValueError("非法文件名")

    output_root = OUTPUT_DIR.resolve()
    destination = (output_dir or OUTPUT_DIR).resolve()

    # output_dir 可以是 outputs 本身，也可以是 outputs 的子目录，
    # 但不能指向 outputs 之外。
    if destination != output_root and output_root not in destination.parents:
        raise ValueError("只允许写入 outputs 目录")

    destination.mkdir(parents=True, exist_ok=True)

    target = (destination / filename).resolve()

    if target.parent != destination:
        raise ValueError("非法输出路径")

    return target



def save_artifact(
    artifact_type: str,
    content: Any,
    output_name: str,
    *,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    suffix = Path(output_name).suffix.lower()
    if suffix not in {".json", ".md", ".txt"}:
        raise ValueError("只允许保存 JSON、Markdown 或文本文件")
    path = _safe_output_path(output_name, output_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".json":
        text = json.dumps(content, ensure_ascii=False, indent=2, default=str)
    elif isinstance(content, str):
        text = content
    else:
        text = json.dumps(content, ensure_ascii=False, indent=2, default=str)
    path.write_text(text, encoding="utf-8")
    return {
        "artifact_type": artifact_type,
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def build_evidence_markdown(cards: list[EvidenceCard]) -> str:
    lines = [
        "# 论文证据表",
        "",
        "| ID | 年份 | 论文 | 研究问题 | 方法 | 主要发现 | 局限性 |",
        "|---|---:|---|---|---|---|---|",
    ]
    for card in cards:
        authors = ", ".join(card.authors[:3])
        if len(card.authors) > 3:
            authors += " et al."
        title = f"[{card.title}]({card.url})<br>{authors}"
        findings = "；".join(card.main_findings).replace("|", "\\|")
        limitations = "；".join(card.limitations).replace("|", "\\|")
        row = [
            card.paper_id,
            str(card.year),
            title.replace("|", "\\|"),
            card.research_problem.replace("|", "\\|"),
            card.method.replace("|", "\\|"),
            findings,
            limitations,
        ]
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"


def validate_report_citations(report: str, papers: list[Paper]) -> dict[str, Any]:
    allowed = {paper.paper_id for paper in papers if paper.paper_id}
    used = set(re.findall(r"\[(paper_\d{3})\]", report))
    invalid = sorted(used - allowed)
    return {
        "allowed_ids": sorted(allowed),
        "used_ids": sorted(used),
        "invalid_ids": invalid,
        "valid": not invalid and bool(used),
        "coverage": round(len(used & allowed) / max(1, len(allowed)), 3),
    }


def export_research_report(
    report_markdown: str,
    evidence_cards: list[dict[str, Any]],
    papers: list[dict[str, Any]],
    *,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    parsed_papers = [Paper.model_validate(item) for item in papers]
    parsed_cards = [EvidenceCard.model_validate(item) for item in evidence_cards]
    citation_check = validate_report_citations(report_markdown, parsed_papers)
    if citation_check["invalid_ids"]:
        raise ValueError(f"报告包含非法引用：{citation_check['invalid_ids']}")
    if not citation_check["used_ids"]:
        raise ValueError("报告没有使用 [paper_001] 格式的引用")

    if "基于摘要" not in report_markdown and "摘要级" not in report_markdown:
        report_markdown += (
            "\n\n## 研究局限\n\n"
            "本报告主要基于论文题目和摘要生成，属于摘要级初步调研，重要结论仍需结合论文全文核验。\n"
        )

    evidence_markdown = build_evidence_markdown(parsed_cards)
    report_info = save_artifact(
        "research_report",
        report_markdown,
        "review_report.md",
        output_dir=output_dir,
    )

    evidence_info = save_artifact(
        "evidence_table",
        evidence_markdown,
        "evidence_table.md",
        output_dir=output_dir,
    )

    references_info = save_artifact(
        "papers",
        [paper.model_dump(mode="json") for paper in parsed_papers],
        "papers.json",
        output_dir=output_dir,
    )
    return {
        "output_dir": str(output_dir or OUTPUT_DIR),
        "citation_check": citation_check,
        "files": [report_info, evidence_info, references_info],
    }


def append_run_log(payload: dict[str, Any]) -> str:
    path = _safe_output_path("runs.jsonl")
    record = {"created_at": datetime.now(timezone.utc).isoformat(), **payload}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return str(path)

