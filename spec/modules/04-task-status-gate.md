---
id: MOD-04
name: 状态校验与门禁
layer: L4 能力层（MCP → CRM 状态机）
contracts: [contracts/task-status.schema.json]
domain: [domain/state-machine.yaml, domain/error-codes.yaml]
acceptance: [AC-X-05, AC-X-08, AC-F-02]
prd_requirements: [FR-3.3.4]
---

# MOD-04 · 状态校验与门禁

## 职责
进入办理页前实时校验任务状态与门禁。校验逻辑的权威实现在 CRM 基座 SOP 状态机；本模块只做查询转发与阻断，前端不做任何旁路判断。

## 规则
- **MOD-04-R1** 每次进入办理页都实时调用 `crm.task.status`，禁止复用列表页快照。
- **MOD-04-R2** `status=done`：提示「该任务已由 {owner} 于 HH:MM 办结」，提交按钮置灰。
- **MOD-04-R3** `gate_ok=false`：阻断进入并列出 `gate_missing`，不提供「仍要进入」入口。
- **MOD-04-R4** 校验超时：阻断进入提示重试，禁止乐观放行。
- **MOD-04-R5** 门禁数据缺失：`gate_ok=false`、`gate_missing=["门禁状态未知"]`，同样阻断。
- **MOD-04-R6** 任务存在但无权限：按 WS_404 处理，不区分「不存在」与「无权限」。
- **MOD-04-R7** 同一 `project_id+task_key` 只允许一个活跃会话；第二人进入只读，提示「X 正在办理」。

## 验收
- A 办结后 B 点同一任务被拦截，提示含办结人姓名与时间。
- 手工撤销门禁事件后，后续任务进入被阻断并写明缺失条件。
- 两人同时进入同一任务，第二人只读。

## 不做
- 不在本产品侧实现状态机迁移逻辑（只做查询与校验）。
