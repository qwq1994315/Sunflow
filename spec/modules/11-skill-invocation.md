---
id: MOD-11
name: Skill 调用
layer: L2→L4（子 Agent → MCP → Skill）
contracts: [contracts/skill-call.schema.json]
domain: [domain/roles.yaml, domain/numeric-rules.yaml, domain/events.yaml]
acceptance: [AC-S-01, AC-S-02, AC-S-03, AC-S-04]
prd_requirements: [FR-3.8.1, FR-3.8.2]
---

# MOD-11 · Skill 调用

## 职责
为 `fill_strategy=skill_call` 的字段提供计算能力（成本/报价/技经/红线/合规）。

## 规则
- **MOD-11-R1** 触发条件唯一：Routine 字段声明了 `compute_by=skill_name`。模型不得自行决定调用未声明的 Skill。
- **MOD-11-R2** 挂载校验：`skill_name` 必须在当前角色 Persona 的 `skills` 清单内，否则拒绝并记 `action_rejected`。
- **MOD-11-R3** 调用路径：子 Agent → MCP → Skill；Skill 的外部依赖（成本库、电价库）同样经 MCP，禁止 Skill 直连外部系统。
- **MOD-11-R4** 超时 ≤8s；超时中断降级，字段进 `unresolved` 并退化为手填，不阻塞整张表单。
- **MOD-11-R5** 幂等键 = `project_id + task_key + skill_name + 参数哈希`；同键重放返回首次结果，不产生重复计费。
- **MOD-11-R6** 结果仅写入声明了 `compute_by` 的字段，不得扩散到其他字段。
- **MOD-11-R7** 用户可覆盖 Skill 结果，需填理由，记 `override` 事件。
- **MOD-11-R8** 数值口径遵循 `domain/numeric-rules.yaml`，Skill 不得自行定义精度/单位/舍入。
- **MOD-11-R9** `finance.redline` 返回 `block` 时禁止提交。

## 边界与异常
| case | behavior |
|---|---|
| Skill 未注册/名称错误 | 字段进 `unresolved`，日志告警，不报错给用户 |
| 必填输入为空 | 不调用，字段标「缺少输入」并列出缺哪些 |
| 业务规则拒绝（如容量为 0） | 返回 `error_code` + 人话说明，字段标红 |
| 结果超合理区间 | 写入但标黄：「结果超出常见范围，请核对」 |

## 验收
- 断电重放同一请求，成本库无重复计费。
- Skill 超时后表单其余分组可正常确认与提交。
- 同一参数计算 10 次结果完全一致。

## 不做
- 不在 Skill 内做权限判定（已在 MCP）；不做 Skill 间互相调用。
