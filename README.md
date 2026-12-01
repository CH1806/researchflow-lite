# ResearchFlow Lite

一个可以在一天内完成并用于课程演示的多智能体科研调研项目。

用户输入研究主题后，系统会：

1. Planner 生成研究问题和英文检索词；
2. Researcher 通过自定义 MCP Server 检索 arXiv 真实论文；
3. MCP Tool 去重、排序并分配 `paper_001` 格式的 ID；
4. Researcher 根据题目和摘要建立证据卡片；
5. Writer 生成带引用的中文初步文献综述；
6. Reviewer 检查非法引用和过度推断；
7. 低于 80 分时修改一次；
8. 导出报告、证据表、论文元数据和质量报告。

> 注意：当前版本主要基于论文题目和摘要，属于初步调研工具，不能替代全文阅读。

## 1. 项目架构

```mermaid
flowchart LR
    U[用户研究主题] --> P[Planner Agent]
    P --> R[Researcher Agent]
    R --> M[Research MCP Server]
    M --> S[search_papers]
    M --> K[rank_papers]
    R --> W[Writer Agent]
    W --> V[Reviewer Agent]
    V -->|低于80分| W
    V --> E[导出报告和证据表]
```

## 2. 自定义 MCP Tool

| Tool | 作用 |
|---|---|
| `search_papers` | 调用 arXiv API；网络失败时读取缓存 |
| `rank_papers` | 去重、关键词相关性排序、分配 paper_id |
| `save_artifact` | 安全保存 JSON/Markdown 中间产物 |
| `export_research_report` | 验证引用并导出报告、证据表和论文列表 |

## 3. 安装

推荐 Python 3.11 或 3.12。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

也可以使用 uv：

```powershell
uv venv
uv pip install -r requirements.txt
```

## 4. 配置

复制环境变量模板：

```powershell
Copy-Item .env.example .env
```

编辑 `.env`：

```env
OPENAI_API_KEY=第三方平台的API_KEY
OPENAI_BASE_URL=https://第三方平台地址/v1
OPENAI_MODEL=第三方平台实际提供的模型ID
OPENAI_API_MODE=chat_completions
OPENAI_DISABLE_TRACING=true
ARXIV_MAX_RESULTS_PER_QUERY=8
RESEARCHFLOW_OUTPUT_DIR=outputs
```

第三方平台通常只兼容 Chat Completions，因此默认使用：

```env
OPENAI_API_MODE=chat_completions
```

如果平台文档明确说明支持 OpenAI Responses API，才改为：

```env
OPENAI_API_MODE=responses
```

`OPENAI_BASE_URL` 是否以 `/v1` 结尾必须按照第三方平台文档填写，不要重复写成 `/v1/v1`。
模型名称也必须使用第三方平台给出的模型 ID，例如 `deepseek-chat`、`qwen-plus` 或平台自定义名称，而不是随意填写。

第三方 API Key 通常无法向 OpenAI 上传 Tracing，所以默认关闭 tracing：

```env
OPENAI_DISABLE_TRACING=true
```

不要把 `.env` 提交到 Git。

## 5. 启动 Web 页面

```powershell
.\.venv\Scripts\streamlit run streamlit_app.py
```

浏览器打开终端显示的本地地址。

## 6. 命令行运行

```powershell
.\.venv\Scripts\python -m researchflow.cli `
  "大语言模型多智能体系统中的协作与任务规划" `
  --year-from 2023 `
  --year-to 2026 `
  --papers 6
```

## 7. 单独启动 MCP Server

```powershell
.\.venv\Scripts\python -m researchflow.mcp_server
```

MCP 使用 stdio 通信。正常启动后不会打印普通日志，因为普通标准输出会破坏 MCP 协议。

## 8. 运行测试

```powershell
.\.venv\Scripts\python -m pytest -q
```

当前测试覆盖：

- 标题标准化；
- 论文去重；
- paper_id 分配；
- 空结果；
- 非法文件后缀；
- 非法引用；
- 证据表导出；
- 摘要级调研限制。

## 9. 输出文件

成功执行后，`outputs` 包含：

```text
outputs/
├── 20261201_153045_123456_研究主题/
│   ├── research_plan.json
│   ├── selected_papers.json
│   ├── evidence_cards.json
│   ├── quality_report.json
│   ├── papers.json
│   ├── evidence_table.md
│   └── review_report.md
└── runs.jsonl
```
每次调研都会创建独立的时间戳目录，因此不会覆盖以前的运行结果。
`runs.jsonl` 位于 `outputs` 根目录，用于记录所有成功运行的摘要和对应输出目录。


## 10. 关键文件

```text
researchflow/
├── agent_factory.py   # 定义 Planner、Researcher、Writer、Reviewer
├── config.py          # 环境变量和目录配置
├── core.py            # arXiv、去重、排序、导出等确定性逻辑
├── mcp_server.py      # 把 core.py 包装成 MCP Tool
├── orchestrator.py    # 多智能体执行流程
├── schemas.py         # Pydantic 结构化输出
└── cli.py             # 命令行入口

skills/literature_review/SKILL.md  # 多智能体操作规程
streamlit_app.py                   # Web 演示页面
```

## 11. 演示建议

演示主题：

```text
大语言模型多智能体系统中的协作与任务规划
```

演示顺序：

1. 展示 Planner 生成的三个检索词；
2. 展示 MCP Tool 列表；
3. 展示真实论文标题和 URL；
4. 展示证据卡片；
5. 展示初稿评分；
6. 如果触发修改，展示修改前后分数；
7. 展示最终 Markdown 报告和引用检查结果。

## 12. 已知限制

- 当前只检索 arXiv；
- 当前主要分析标题和摘要；
- 相关性排序使用关键词规则，不是语义向量；
- Reviewer 仍由大模型实现，评价不完全客观；
- 每次最多进行一次修改；
- arXiv 有请求频率限制，程序会主动限制请求速度并提供缓存回退。
