---
id: MOD-10
name: 冲突消解
layer: L2 编排层（确定性执行，不依赖模型）
contracts: [contracts/agent-output.schema.json]
domain: [domain/conflict-rules.yaml, domain/permissions.yaml, domain/events.yaml]
acceptance: [AC-E-03, AC-E-04]
prd_requirements: [FR-3.5.4]
---

# MOD-10 · 冲突消解

## 职责
对同一字段的多个候选（facts 确权值 / 提取值 / Skill 计算值）执行冲突判定与裁决。**判定与裁决由编排层确定性代码执行，不依赖模型**——模型只负责把候选放进 `conflicts[]`，不自行选择。

## 规则
- **MOD-10-R1** 判定条件、裁决顺序、处理矩阵全部来自 `domain/conflict-rules.yaml`，实现必须逐条对应。
- **MOD-10-R2** 冲突不阻断提交；但**必填字段处于冲突状态时不允许提交**（必须先选一个）。
- **MOD-10-R3** 用户每次选择记 `conflict_resolved` 事件（最终值 + 放弃值）。
- **MOD-10-R4** 人工覆盖权威值必须填写理由，记 `override` 事件（权威源见 `domain/permissions.yaml` field_authority）。
- **MOD-10-R5** 跨角色冲突按字段 `authority_role` 裁决：非权威方标「已失效」，不可强行覆盖，可备注说明。
- **MOD-10-R6** 判定前先去重（同一材料重复上传不产生假冲突）。

## 边界与异常
| case | behavior |
|---|---|
| 候选值 >3 个 | 只展示前 3（按来源优先级），其余折叠「查看全部候选」 |
| 冲突字段非必填 | 允许留空提交，冲突标记保留在审计 |
| 字段类型不同（文本 vs 数字） | 不自动转换，按「不可比」标黄并列，由人选 |

## 验收
- 四类冲突（超容差/同优先级/与 CRM 冲突/跨角色）各构造一例，UI 表现与处理矩阵一致。
- 必填字段冲突未解决时提交被阻断并高亮定位。

## 不做
- 不让模型做冲突裁决；不做自动覆盖 CRM 确权值。
