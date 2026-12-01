# 部署说明

## Windows 本地部署

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

在 `.env` 中填写第三方平台的 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和 `OPENAI_MODEL`。大多数聚合平台还需要设置 `OPENAI_API_MODE=chat_completions`，然后启动：

```powershell
streamlit run streamlit_app.py
```

## 命令行部署验证

```powershell
python -m pytest -q
python -m researchflow.cli "LLM multi-agent collaboration" --papers 5
```

## 演示前检查

1. `.env` 中存在有效 API Key；
2. `demo/cached_papers.json` 中已有缓存；
3. `pytest -q` 全部通过；
4. `outputs` 目录可写；
5. 使用固定演示主题完整运行一次；
6. 录屏前不要升级依赖。
