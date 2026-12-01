# 设计文档

## 1. 目标

ResearchFlow Lite 解决普通 LLM 文献综述容易产生虚假引用、无法复现检索过程的问题。

系统将任务拆成四个角色：

- Planner：生成检索计划；
- Researcher：调用 MCP 检索和整理论文；
- Writer：根据证据卡片写报告；
- Reviewer：检查引用与过度推断。

## 2. 为什么使用 MCP

LLM 负责非确定性的语言理解和写作，MCP Tool 负责确定性工作：

- 调用真实论文 API；
- 规范化元数据；
- 去重与排序；
- 安全保存文件；
- 验证引用 ID。

MCP Server 是工具容器，四个 MCP Tool 才是自定义 Tool。

## 3. 数据结构

所有 Agent 之间通过 Pydantic Schema 传递数据，避免依赖自由文本：

- `ResearchPlan`
- `Paper`
- `EvidenceCard`
- `ResearcherOutput`
- `ReviewResult`

## 4. 自适应

系统实现两个有限自适应机制：

1. Researcher 在论文不足时可以扩大检索一次；
2. Reviewer 评分低于 80 时，Writer 根据问题修改一次。

系统设置最大重试和最大修改次数，防止无限循环。

## 5. 缓存机制

每次成功检索的论文都会合并写入 `demo/cached_papers.json`。arXiv 请求失败时，系统根据查询词从缓存中筛选结果。

## 6. 安全设计

- 输出文件只能写入 `outputs`；
- 文件名使用 `Path.name` 清除目录穿越；
- 只允许 JSON、Markdown 和文本；
- 报告导出前检查全部 `paper_id`；
- `.env` 默认被 Git 忽略。
