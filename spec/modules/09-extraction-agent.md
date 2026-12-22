---
id: MOD-09
name: 提取与草稿生成（子 Agent）
layer: L2 编排层（子 Agent）
contracts: [contracts/agent-output.schema.json, contracts/source-ref.schema.json, contracts/routine.schema.json]
domain: [domain/field-strategies.yaml, domain/events.yaml]
acceptance: [AC-E-01, AC-E-02, AC-E-05]
prd_requirements: [FR-3.4.3, FR-3.5.1, FR-3.5.3]
---

# MOD-09 · 提取与草稿生成

## 职责
子 Agent（Persona × Routine 组合实例）依据 Routine 字段规则，从 RAG 命中片段提取字段候选值，产出 `contracts/agent-output.schema.json` 定义的严格 JSON。

## Prompt 输入结构（六段，缺任一段不得发起调用）
| 段 | 内容 | 来源 |
|---|---|---|
| 1 角色声明 | 一句话职责 + 关注倾向 | Persona（domain/roles.yaml） |
| 2 任务声明 | 任务名、所属阶段、产出形态 | Routine 元信息 |
| 3 字段契约 | 字段清单 + 标签 + 类型 + 同义词 + 可提取来源 | Routine `fields` |
| 4 事实上下文 | 全量确权事实（已按字段权限过滤） | MOD-06 |
| 5 材料上下文 | RAG 命中片段（含 `ref_id`） | MOD-12 |
| 6 输出要求 | agent-output.schema.json | 本文件 |

Prompt 范例见 `sunflow/docs/PRD-v2-AI-Native-CRM.md` 附录 B（结构不可变，措辞可调）。

## 五条硬约束（缺一不可，验收按条执行）
- **MOD-09-H1** 不得新增/删除/重排字段；未知字段丢弃，缺失必填字段记 `unresolved`，结构变更记 `schema_violation`。
- **MOD-09-H2** 找不到就返回 `null` 或进 `unresolved`，禁止猜测；`confidence<0.5` 且 `source_ref` 为空的值判为猜测，丢弃。
- **MOD-09-H3** 每个值必须带 `source_ref`；`ref_id` 必须来自输入片段；无溯源的 fill 一律作废。
- **MOD-09-H4** `extractable=false` 的字段不得产出值；违反丢弃并记 `action_rejected`。
- **MOD-09-H5** 看板字段不超过 `max_items`；超出截断，保留 `must_show`/`focus`。

## 同义词匹配顺序
精确匹配 → 别名（`synonyms`）匹配 → 模糊匹配；模糊匹配结果档位降为 `infer`。

## 边界与异常
| case | behavior |
|---|---|
| 输出非 JSON / Schema 不符 | 重试 1 次；仍失败返回空 fills，前端显示「AI 未能生成草稿，请手动填写」，不阻断 |
| 输出含结构变更 | 丢弃变更部分，保留合法 fills，记 `schema_violation` |
| 输出截断（超长） | 按 fills 逐条解析，能解析多少用多少，`unresolved` 补全缺失字段 |
| 超时 >15s | 中断本次调用，返回已有部分结果 + `partial=true` |

## 验收
- 构造 5 条违规输出（未知字段、无溯源、猜测值、不可提取字段、超量看板），逐条验证被正确丢弃并留痕。
- 「彩钢瓦面积」出现在文档中仍能提取到 `roof_area_sqm` 且溯源指向该段原文。

## 不做
- 不做表单结构生成；不做多轮对话式澄清（一期无对话）。
