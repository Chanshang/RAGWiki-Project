# 进阶使用

## HTTP API

启动服务：

```bash
.venv/bin/ragwiki --data-dir .ragwiki serve --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000/docs` 使用 Swagger，或用 JSON 导入：

```bash
curl -X POST http://127.0.0.1:8000/v1/documents \
  -H 'content-type: application/json' \
  -d '{"source":"notes.md","title":"Notes","content":"# Notes\n\nKeep decisions documented."}'
```

搜索与问答接口分别为 `POST /v1/search` 和 `POST /v1/ask`。传入 `x-request-id` 可以将一次请求与响应关联起来。

## 接入模型

复制 [`.env.example`](../.env.example)，填写可选的 Embedding 或 Chat 服务配置，再由 shell 或部署平台加载：

```bash
set -a; . ./.env; set +a
.venv/bin/ragwiki --data-dir .ragwiki reindex
```

Embedding 用于提高相近语义内容的召回效果；Chat 服务用于把已召回的片段整理为回答。两者都是可选项，未配置时仍可离线使用关键词检索。

## 访问保护

如果服务需要监听局域网或公网地址，必须设置 `RAGWIKI_API_KEY`。之后每个 `/v1/*` 请求都应携带 `x-api-key`。

## SQL 校验接口

`POST /v1/sql/validate` 是一个独立演示接口：它只检查匿名 SQLite 查询是否为安全的只读查询，不会连接或执行任何数据库。生产环境仍应使用只读账号、权限控制和查询限制。

## 验证

```bash
.venv/bin/python -m unittest discover -s tests -v
```
