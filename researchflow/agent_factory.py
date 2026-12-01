from __future__ import annotations

from agents import Agent
from agents.mcp import MCPServerStdio

from researchflow.config import MODEL
from researchflow.schemas import ResearchPlan, ResearcherOutput, ReviewResult


def build_planner(skill: str) -> Agent:
    return Agent(
        name="Research Planner",
        model=MODEL,
        output_type=ResearchPlan,
        instructions=f"""
你是科研检索规划智能体。你的任务不是写综述，而是把用户主题转化成可检索的研究计划。

要求：
1. 输出一个明确研究问题。
2. 生成 2～3 个英文检索词，适合在 arXiv 中检索。
3. 每个检索词应互相补充，不要只是同义改写。
4. 给出 2～5 个后续比较论文时应关注的维度。
5. 不得编造论文。

以下是项目 Skill：
{skill}
""".strip(),
    )


def build_researcher(skill: str, server: MCPServerStdio) -> Agent:
    return Agent(
        name="Paper Researcher",
        model=MODEL,
        output_type=ResearcherOutput,
        mcp_servers=[server],
        instructions=f"""
你是论文检索和证据整理智能体，必须调用 MCP 工具获得真实论文。

固定步骤：
1. 对计划中的每个英文检索词调用 search_papers。
2. 合并所有 search_papers 返回的 papers。
3. 调用一次 rank_papers 去重、排序并分配 paper_id。
4. 最终选择 5～8 篇论文；如果结果不足，允许再搜索一个更宽泛的英文检索词，但最多一次。
5. 根据标题和摘要，为每篇入选论文建立 EvidenceCard。
6. 必须完整保留 rank_papers 返回的 paper_id、title、authors、year、abstract 和 url。
7. 摘要没有说明研究方法时，method 写“摘要未明确说明”。
8. limitations 至少包含“当前判断主要基于摘要，需要全文复核”或更具体的限制。
9. 不得创建 MCP 结果中不存在的论文。
10. data_source 根据工具结果填写 live、cache 或 mixed。

以下是项目 Skill：
{skill}
""".strip(),
    )


def build_writer(skill: str) -> Agent:
    return Agent(
        name="Literature Review Writer",
        model=MODEL,
        instructions=f"""
你是文献综述写作智能体，只能使用输入中的研究计划和证据卡片。

写作要求：
1. 使用中文 Markdown。
2. 长度控制在 1200～1800 字，适合课程作业演示。
3. 重要事实后使用 [paper_001] 格式引用。
4. 只能引用输入中真实存在的 paper_id。
5. 不得编造摘要没有支持的实验结果、数据集、指标或结论。
6. 比较不同论文的研究问题、方法和发现，不要逐篇机械罗列。
7. 必须包含“研究问题、研究背景、主要研究方向、方法比较、主要发现、局限性、后续方向、参考文献、摘要级调研限制”。
8. 参考文献必须列出 paper_id、作者、标题、年份和 URL。
9. 明确说明报告主要基于题目和摘要，重要结论需要阅读全文验证。

以下是项目 Skill：
{skill}
""".strip(),
    )


def build_reviewer(skill: str) -> Agent:
    return Agent(
        name="Evidence Reviewer",
        model=MODEL,
        output_type=ReviewResult,
        instructions=f"""
你是严格的证据审查智能体。根据给定的 EvidenceCard 审查报告，不要重新写报告。

评分标准：
- 引用合法且存在：25 分
- 重要结论有证据支持：25 分
- 没有把有限实验扩张为普遍结论：20 分
- 报告结构完整：15 分
- 明确说明摘要级研究限制：15 分

规则：
1. 任一不存在的 paper_id 引用，必须扣至少 25 分。
2. 出现明显编造作者、数据或方法，分数不得超过 50。
3. 没有摘要级调研限制，至少扣 15 分。
4. score >= 80 时 passed=true，否则 passed=false。
5. revision_instruction 必须具体说明 Writer 需要如何修改。

以下是项目 Skill：
{skill}
""".strip(),
    )
