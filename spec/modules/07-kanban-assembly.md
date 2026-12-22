---
id: MOD-07
name: 上下文看板装配
layer: L2 编排层（子 Agent）
contracts: [contracts/agent-output.schema.json, contracts/source-ref.schema.json]
domain: [domain/roles.yaml, domain/permissions.yaml]
acceptance: [AC-V-01, AC-V-02, AC-V-03, AC-V-04]
prd_requirements: [FR-3.5.2, FR-3.7.1]
---

# MOD-07 · 上下文看板装配

## 职责
子 Agent 从全量事实（MOD-06）中筛出看板字段，**只读、只给人看、不回写表单**。裁剪只发生在这里——子 Agent 是唯一筛选方。

## 装配算法（确定性优先，模型兜底，严格按序执行）
1. **装 `must_show`**：`key_decision=true` 字段无条件进入，缺值也进（标「待补」）。
2. **装 `focus`**：按 Routine `view_spec.focus` 声明顺序。
3. **模型补充**：在剩余字段中按 Persona `persona_focus` 挑选，直到 `max_items`。
4. 模型补充与 1、2 重复时去重，保留前者。

## 规则
- **MOD-07-R1** 关键字段召回率必须 100%——唯一硬指标，不达标即缺陷。
- **MOD-07-R2** 看板只读，不含任何可编辑控件。
- **MOD-07-R3** 每个看板字段必须带 `source_ref`（缺值字段除外），点击可展开原文。
- **MOD-07-R4** 必须提供「查看全部字段」入口，展示该任务全部字段（含未选中与缺值）。
- **MOD-07-R5** 看板内容在本次会话内稳定，不随滚动/切组重算。
- **MOD-07-R6** 每项含 `field / reason / value / source_ref`（`reason` = 为什么选它）。
- **MOD-07-R7** 同一任务换角色办，表单结构不变，只有看板默认展开项与提示语可不同（AGENTS.md P-1）。

## 边界与异常
| case | behavior |
|---|---|
| 模型只挑出 2 个字段 | 仍展示 must_show 全部 + 2 个，不报错 |
| 模型挑出 > max_items | 截断，保留 must_show / focus 优先 |
| facts 拉取失败 | 看板显示「事实拉取失败，点击重试」，表单区仍可进入 |
| 某字段无权限 | 不进看板，也不出现在「查看全部字段」列表 |
| 该角色对所有看板字段无权限 | 显示「本任务对你无可展示字段」，不显示空白卡片 |
| 溯源原文被撤回/删除 | 标签改「原文不可用」，保留摘录快照 |

## 验收
- 模型补充结果强制置空后，看板仍完整展示全部 must_show。
- facts 缺 3 个字段时，看板对应位置显示「待补」而非消失。
- `real` 字段可展开原文摘录+元信息；`infer` 不展示伪造原文。

## 不做
- 不做看板上的改值入口；不做看板内容的个性化学习。
