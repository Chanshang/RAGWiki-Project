# Architecture

## 模块边界

| 模块 | 负责 | 不负责 |
| --- | --- | --- |
| `documents` / `database` | SQLite 迁移、版本、分块、FTS5 与审计事务 | 模型调用、召回排序 |
| `chunking` | 文本规范化与标题/段落分块 | 存储、检索 |
| `retrieval` | BM25、向量余弦、RRF 与引用结果 | 文档写入、Prompt |
| `embeddings` / `rag` | 可选模型适配、有界上下文和引用校验 | 存储密钥、伪造无模型答案 |
| `api` / `cli` | 对外输入输出、认证、运行入口 | 直接读写 SQLite 表 |
| `sql_guard` | 匿名 SQLite SQL 的 AST 只读校验 | 执行 SQL、权限注入 |

## 数据流

```text
导入文本 → UTF-8/大小/类型校验 → 分块
       → SQLite 单事务（版本、chunks、FTS5、审计）

问题 → BM25 + 可选向量 → RRF → 片段 + 引用 → 可选 LLM
```

活动索引只包含 `active` 文档的 `current_version` 分块；新版本与软删除会移除旧 FTS5 条目，历史正文与审计记录保留。

## 信任边界

- 上传内容、查询与 LLM 输出均视为不可信输入。
- 模型密钥只取自环境变量，不写入 SQLite、审计或响应。
- 没有 LLM 时返回 `retrieval_only`；有 LLM 时回答必须携带真实召回引用，否则返回 `generation_failed` 且保留检索结果。
- 无 API Key 只能监听 loopback；SQL 模块仅验证，不连接外部数据库。

SQLite + FTS5 的目标是离线、单机和小规模演示。多租户、高并发或海量向量场景应采用隔离的元数据、全文检索、向量检索与审计服务。
