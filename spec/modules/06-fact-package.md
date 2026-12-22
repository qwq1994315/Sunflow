---
id: MOD-06
name: 事实包获取（全量，不裁剪）
layer: L4 能力层（MCP → CRM）
contracts: [contracts/fact-package.schema.json]
domain: [domain/permissions.yaml, domain/events.yaml]
acceptance: [AC-X-09]
prd_requirements: [FR-3.3.2]
---

# MOD-06 · 事实包获取

## 职责
按 `project_id` 一次返回该项目全部权限内确权事实。**不做字段裁剪**——裁剪只发生在子 Agent 侧（MOD-07 看板装配）。MCP 若先裁一遍，子 Agent 看不到裁剪依据，同一份数据被筛两次，且换角色看板会失真。

## 规则
- **MOD-06-R1** 唯一过滤是数据权限与字段权限：无权实体整块不返回；无权字段不出现在 `entities` 与 `field_meta`，且不返回空占位（避免通过缺值反推字段存在）。
- **MOD-06-R2** 返回体必带 `field_count` 与 `payload_bytes`；超 512KB 记 `fact_payload_large` 事件并告警，**但仍不裁剪**（超限应查权限配置是否过宽，不是改接口）。
- **MOD-06-R3** 会话级缓存：同一 `project_id` 事实包缓存 TTL 300 秒；切分组、重进同一任务不重复拉取；`refresh=true` 强制重拉。
- **MOD-06-R4** 事实来源恒为 `CRM`（确权值），与 fills 里的 AI 候选值严格区分。
- **MOD-06-R5** 返回体 >5MB 时按实体分页（`page/page_size`），前端并行取完合并；分页不是裁剪。

## 边界与异常
| case | behavior | error |
|---|---|---|
| 项目不存在或无权 | 不区分「不存在」与「无权限」 | WS_404 |
| 超时 >5s | `entities={}` + `degraded=true`，看板「事实拉取失败，点击重试」；**不得用过期缓存顶替** | WS_503 |
| 全部字段缺值 | 看板全「待补」，正常渲染 | — |

## 验收
- 同项目连续两次进入，第二次命中缓存无重复请求。
- 移除某字段权限后，该字段既不在 `entities` 也不在 `field_meta`。
- 构造 300 字段大项目，分页合并后 `field_count` 与全量一致。

## 不做
- 不做按字段清单的接口级裁剪；不做跨项目批量拉取。
