# RAGWiki Project

一个可本地运行、面向个人或小团队知识库的 Wiki + RAG 后端。它将 Markdown/TXT 保存为可追溯版本，默认用 SQLite FTS5 执行离线关键词检索；配置兼容 Embedding 和 LLM 后可升级为混合检索与带引用的问答。

> 这是通用化重实现项目。所有示例均为虚构内容；不包含任何组织数据、内部配置、生产部署脚本或凭据。

## 能做什么

- 导入单个或递归目录中的 `.md` / `.txt`；相同来源的新内容创建版本，重复导入幂等。
- SQLite 持久化正文、版本、分块、向量与审计事件；删除是软删除，历史版本保留。
- 无模型、无网络时即可使用 SQLite FTS5 BM25 搜索和检索式问答。
- 可选 OpenAI-compatible / `sentence-transformers` Embedding，用向量相似度 + RRF 混合检索。
- 未配置 LLM 时返回 `retrieval_only` 及引用；配置 OpenAI-compatible Chat API 后，只接受包含实际引用的答案。
- 提供 CLI、Swagger/OpenAPI、以及独立的 SQL AST 只读验证接口。

## 架构

```text
Markdown / TXT → 校验 / 分块 → SQLite（文档、版本、审计）→ FTS5
用户问题 ─────────────────────→ BM25 + 可选向量 → RRF → 引用
                                                       ├─ 无 LLM：retrieval_only
                                                       └─ 有 LLM：带引用回答
```

详见 [架构说明](docs/architecture.md) 和 [完整设计](docs/superpowers/specs/2026-08-20-RAGWiki完整通用版设计.md)。

## 5 分钟运行

要求：Python 3.10+ 和带 FTS5 的 SQLite。以下流程不调用外部模型。

```bash
git clone git@github.com:Chanshang/RAGWiki-Project.git
cd RAGWiki-Project
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

.venv/bin/ragwiki --data-dir .ragwiki init --json
.venv/bin/ragwiki --data-dir .ragwiki ingest examples/knowledge --tag demo --json
.venv/bin/ragwiki --data-dir .ragwiki list --json
.venv/bin/ragwiki --data-dir .ragwiki search "knowledge updates" --top-k 3 --json
.venv/bin/ragwiki --data-dir .ragwiki ask "How should knowledge be updated?" --json
```

最后一条在未配置 LLM 时会返回 `answer: null`、`generation_mode: "retrieval_only"` 与文档引用。目录导入保留相对路径，所以 `engineering/guide.md` 与 `people/guide.md` 是不同文档。数据目录 `.ragwiki/` 已被 Git 忽略。

## HTTP API

```bash
.venv/bin/ragwiki --data-dir .ragwiki serve --host 127.0.0.1 --port 8000
```

访问 `http://127.0.0.1:8000/docs` 查看 Swagger。可用 JSON 导入、搜索和问答：

```bash
curl -X POST http://127.0.0.1:8000/v1/documents -H 'content-type: application/json' \
  -d '{"source":"notes.md","title":"Notes","content":"# Notes\n\nKeep decisions documented.","tags":["demo"]}'
curl -X POST http://127.0.0.1:8000/v1/search -H 'content-type: application/json' \
  -d '{"question":"How are decisions recorded?","top_k":3}'
```

每个成功响应都包含 `request_id`（也可传 `x-request-id`）。配置 `RAGWIKI_API_KEY` 后，所有 `/v1/*` 路由需提供 `x-api-key`；无 API Key 时服务拒绝监听非 loopback 地址。

## 可选模型配置

复制 [`.env.example`](.env.example) 并按实际服务填写。项目不自动读取 `.env`，可以由 shell 或部署平台加载：

```bash
set -a; . ./.env; set +a
.venv/bin/ragwiki --data-dir .ragwiki reindex --json
.venv/bin/ragwiki --data-dir .ragwiki ask "Your question" --json
```

默认 `RAGWIKI_EMBEDDING_PROVIDER=none`。远程服务均走 OpenAI-compatible API；密钥只从环境读取，不写入数据库、审计事件或响应。

## 接口与安全边界

| 能力 | CLI | HTTP |
| --- | --- | --- |
| 初始化 | `ragwiki init` | `GET /health/ready` |
| 导入、版本、删除 | `ingest` / `list` / `show` / `delete` | `/v1/documents` |
| 搜索、问答、重建 | `search` / `ask` / `reindex` | `/v1/search`、`/v1/ask`、`/v1/index/rebuild` |
| SQL 校验 | — | `POST /v1/sql/validate` |

SQL 接口只使用 SQLGlot AST 验证匿名 SQLite SQL：仅单条 `SELECT` / `WITH … SELECT`、允许表 `workspace_activity` / `project_tasks` 且命名参数精确匹配。它不连接或执行任何数据库；生产环境仍需只读账号、行列级权限、限流和审计。

## 开发与当前边界

```bash
.venv/bin/python -m unittest discover -s tests -v
```

测试覆盖版本、软删除、分块、BM25、RRF、引用约束、API Key、监听保护及 SQL AST 策略。第一版只提供后端、CLI 和 API；SQLite + FTS5 适合本地和小规模演示，不是高并发或大规模向量库方案。

## License

[MIT](LICENSE)
