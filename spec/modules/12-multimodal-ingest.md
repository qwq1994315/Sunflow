---
id: MOD-12
name: 多模态数据接入（飞书拉取 + 附件解析 + 知识检索）
layer: L4 能力层（MCP → BOT 知识库/飞书连接器）
contracts: [contracts/mcp-tools.yaml (crm.feishu.pull / crm.materials.upload / crm.knowledge.search)]
domain: [domain/integration-feishu.yaml, domain/memory-policy.yaml]
acceptance: [AC-E-01, AC-E-06, AC-E-07, AC-C-01, AC-C-03, AC-C-04]
prd_requirements: [FR-3.6.1, FR-3.6.2, FR-3.6.3, FR-3.7.2]
---

# MOD-12 · 多模态数据接入

## 职责
CRM 侧只做三件事：**声明要哪些数据源、声明检索参数、消费返回结果**。解析链路、向量库、消息缓存全部由 BOT 提供，不在 CRM 内另建（AGENTS.md §2 原则 5）。

## 规则
- **MOD-12-R1** 按需拉取：只有进入任务且 Routine 声明了 `data_sources.feishu` 时才调用；未进任务零调用。
- **MOD-12-R2** 拉取窗口、缓存、并发、页数上限、退避策略全部来自 `domain/integration-feishu.yaml`。
- **MOD-12-R3** 附件原件存 CRM 基座（项目归属 + 字段权限）；BOT 知识库只做解析/切片/索引，不存原件。
- **MOD-12-R4** 附件解析异步：上传即返回 `file_id + parse_status=pending`；产物（文本+页码/时间戳+置信度）随 `doc_ref` 可回溯。
- **MOD-12-R5** 附件必须绑定 `project_id`；未关联项目的附件不进入任何提取流程。
- **MOD-12-R6** 知识空间严格 `crm.project.{project_id}`；检索强制空间过滤，禁止跨项目召回。
- **MOD-12-R7** 检索参数：`top_k=8`，相似度阈值 0.72；命中必须带出处（`ref_id` + 原文摘录 + 元信息）。
- **MOD-12-R8** 检索结果进入提取前，CRM 侧按 Routine `sources` 再过滤一次（不依赖平台）。
- **MOD-12-R9** 语音：下载临时文件 → ASR → 转写文本进提取；音频随会话结束清理；一期不做说话人分离。
- **MOD-12-R10** 拉取前校验用户是否为目标群成员/文档有授权；越权请求返回 404（不区分「不存在」）。

## 边界与异常
| case | behavior |
|---|---|
| 知识空间不存在 | 首次写入自动创建；读不到返回空不报错 |
| 平台检索超时 | 降级 BM25，溯源标 `retrieval=keyword` |
| 无命中 | 返回空，字段进 `unresolved`，不生成猜测值 |
| 命中置信度 0.72–0.8 | 允许生成草稿，`confidence` 取检索分，UI 标黄 |
| 平台配额 429 | 按退避策略，本次检索降级 |
| 扫描件无文字层 | 走 OCR；置信度 <0.6 段落标黄提示人工核对 |
| 格式不支持/超大小 | 上传前拦截，提示支持的格式与上限 |
| ASR 失败 | 该条语音记不可提取，其余正常 |

## 验收
- 不进任务时监控无飞书调用；同一数据源 30 分钟内二次进入命中缓存。
- 两个项目构造相似文档，检索互不召回。
- 平台检索不可用时功能可用且标注降级。
- 上传 20 页扫描 PDF，60s 内 `pending→parsing→done`，期间其他组可填。

## 不做
- 不做全量消息同步；不建消息库/数据湖；不做企业微信/邮件/电话录音（二期）。
