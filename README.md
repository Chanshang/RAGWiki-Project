# RAGWiki Project

把团队文档变成一个能检索、能问答的本地知识库。

你可以先把 Markdown 或 TXT 文档导入为 Wiki 知识，再围绕这些内容搜索和提问。回答始终附带来源，方便回到原文核对。

## 它是怎么工作的？

```text
写文档 / 整理 Wiki
        ↓
导入 RAGWiki
        ↓
搜索或提问
        ↓
得到答案和对应文档来源
```

这就是项目当前的核心：先建立 Wiki 知识，再在它之上做 RAG 检索和问答。

## 三步开始使用

需要 Python 3.10+。

```bash
git clone git@github.com:Chanshang/RAGWiki-Project.git
cd RAGWiki-Project
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

初始化本地知识库：

```bash
.venv/bin/ragwiki --data-dir .ragwiki init
```

导入你的文档。可以导入一个文件，也可以导入整个目录：

```bash
.venv/bin/ragwiki --data-dir .ragwiki ingest examples/knowledge
# 或：.venv/bin/ragwiki --data-dir .ragwiki ingest ./my-notes
```

开始搜索和提问：

```bash
.venv/bin/ragwiki --data-dir .ragwiki search "knowledge updates"
.venv/bin/ragwiki --data-dir .ragwiki ask "How should knowledge be updated?"
```

未配置模型时，`ask` 会直接给出最相关的文档片段和引用；这已经可以用于查找资料。配置模型后，它会基于这些片段整理成带引用的自然语言回答。

## 支持什么

| 能力 | CLI | HTTP API |
| --- | --- | --- |
| 初始化知识库 | `ragwiki init` | `GET /health/ready` |
| 导入、查看、版本、删除 | `ingest` / `list` / `show` / `delete` | `/v1/documents` |
| 搜索、问答、重建索引 | `search` / `ask` / `reindex` | `/v1/search`、`/v1/ask`、`/v1/index/rebuild` |
| SQL 安全校验 | — | `POST /v1/sql/validate` |

启动 API：

```bash
.venv/bin/ragwiki --data-dir .ragwiki serve
```

访问 `http://127.0.0.1:8000/docs` 查看和测试全部接口。

## 模型配置

默认无需模型即可完成文档导入和关键词检索。

如需语义检索和自然语言回答，复制 [`.env.example`](.env.example)，配置 Embedding 与 OpenAI-compatible Chat 服务：

```bash
set -a; . ./.env; set +a
.venv/bin/ragwiki --data-dir .ragwiki reindex
```

- Embedding：提高相近语义内容的召回效果。
- Chat 模型：根据检索到的文档生成带引用的回答。
- 未配置模型：`ask` 返回相关片段和来源，不会伪造回答。

## 常用命令

```bash
# 查看已导入的文档
ragwiki --data-dir .ragwiki list

# 查看某份文档和历史版本
ragwiki --data-dir .ragwiki show <document-id>

# 删除一份文档（历史版本仍保留）
ragwiki --data-dir .ragwiki delete <document-id>
```

## API 和进阶使用

如果你想从别的程序导入文档，或接入模型服务，可以启动本地 API：

```bash
.venv/bin/ragwiki --data-dir .ragwiki serve
```

然后访问 `http://127.0.0.1:8000/docs` 查看可调用接口。模型配置、接口示例和 SQL 安全校验见 [进阶使用说明](docs/advanced-usage.md)。

## 当前状态

项目已经具备完整的 Wiki 存储、版本管理、检索和问答后端。第一版暂未提供浏览器端 Wiki 页面；后续可以在现有 API 之上增加文档浏览、目录导航和对话界面。

## License

[MIT](LICENSE)
