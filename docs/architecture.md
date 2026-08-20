# Architecture

## 组件职责

| 组件 | 输入 | 输出 | 责任 |
| --- | --- | --- | --- |
| Asset Indexer | Markdown / YAML 资产 | 资产清单 | 生成稳定 ID、摘要、标签和内容哈希。 |
| Semantic Catalog | 实体、字段、指标定义 | 可路由上下文 | 约束可检索概念与允许的分析范围。 |
| Query Contract | 用户问题、会话上下文 | 结构化请求 | 在边界处校验输入、关联 ID 和参数。 |
| Retrieval Router | 问题、资产清单、语义目录 | 引用集合 / 查询计划 | 决定走文档召回、结构化分析或混合路径。 |
| SQL Safety Guard | 候选 SQL、参数、表白名单 | 已验证 SQL / 拒绝理由 | 以默认拒绝策略保护数据访问。 |
| Audit Sink | 请求、引用、决策、结果摘要 | 追加事件 | 为排障与复盘保留最小可用证据。 |

## 查询流程

1. 客户端提交带 `request_id` 的问题与命名参数。
2. `Query Contract` 校验基础格式，并为后续记录创建关联 ID。
3. `Retrieval Router` 使用语义目录限定召回范围；文档路径返回引用，分析路径生成候选 SQL。
4. `SQL Safety Guard` 验证语句类型、分隔符、注释、表名和参数集合。拒绝时直接返回原因，不执行重试。
5. 通过校验的只读查询才可交给数据适配器；回答携带引用和审计摘要。

## 信任边界

```text
Untrusted: question / LLM candidate SQL
               │
               v
        contract validation
               │
               v
       semantic allow-list
               │
               v
        SQL safety guard
               │
               v
Trusted: read-only adapter / audit sink
```

LLM 被视为不可信的计划生成器，而不是数据库调用方。除了 SQL Guard，生产接入仍应采用最小权限凭据、网络隔离、查询超时和速率限制，形成纵深防御。

## 数据资产生命周期

知识资产由人工维护，索引器只读取明确指定的目录。每次构建通过内容哈希识别变更，并输出不含正文的 manifest。这样，检索服务既能获取必要的来源信息，又不需要把原始资产复制到审计日志中。

## 非目标

- 不实现完整模型服务、向量数据库或数据库连接器；
- 不提供任何真实组织、客户、产品或经营数据；
- 不把安全校验视为权限系统的替代品。
