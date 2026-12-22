---
id: MOD-14
name: 提交与流转
layer: L1→L4→L5（办理页 → MCP → CRM）
contracts: [contracts/submit.schema.json]
domain: [domain/state-machine.yaml, domain/error-codes.yaml, domain/degradation.yaml]
acceptance: [AC-X-07, AC-J-01, AC-J-02, AC-F-01]
prd_requirements: [FR-3.3.5, FR-3.7.4]
---

# MOD-14 · 提交与流转

## 职责
汇总提交：校验 → 写回 CRM → 状态迁移 → 门禁事件 → 下游任务按 `owner_role` 派发（派发由 CRM 执行，本产品不自行派发）。

## 规则
- **MOD-14-R1** 只提交 `confirmed=true` 且非空的字段；不提交空值占位。
- **MOD-14-R2** 幂等键必填 = `project_id + task_key + session_id`；同键重放返回首次结果，`record_id` 不变。
- **MOD-14-R3** 事务边界 = 单个子任务的一次提交；部分字段失败即整体失败，不做部分成功。
- **MOD-14-R4** `decision=reject`：任务退回上一节点，`comment` 必填，不允许空驳回。
- **MOD-14-R5** 提交前校验（阶段④）：必填已确认、无未解决冲突（必填字段）、无 `parse_status=parsing` 的关键材料。
- **MOD-14-R6** 提交中按钮锁定，禁止重复点击。
- **MOD-14-R7** 提交失败保留全部状态可重试；重试沿用同一幂等键。
- **MOD-14-R8** 提交成功跳转「任务办结」页，展示门禁事件与下游任务。
- **MOD-14-R9** 门禁事件发送失败：任务标记「已办结 · 流转待重试」，后台补偿，前端提示「下游任务稍后出现」。
- **MOD-14-R10** 门禁事件去重，不多发。
- **MOD-14-R11** AI 不得自动提交：所有落库必须由人点击确认（`confirmed=true`）。

## 边界与异常
| case | behavior | error |
|---|---|---|
| 提交瞬间任务被他人办结 | 展示办结人与时间，表单保留只读 | WS_409 |
| 必填未确认 | 阻断，滚动并高亮第一个未确认项 | WS_422 |
| 写回成功但响应超时 | 重试沿用同一幂等键，返回首次 `record_id` | — |
| 提交时附件仍在解析 | 关联必填字段未确认则阻断，提示等待或手填 | — |

## 验收
- 断网重试同一笔提交，CRM 只产生一条记录。
- `reject` 未填意见无法提交。
- 提交中刷新页面，重进后表单状态与提交前一致。

## 不做
- 不做批量提交；不做定时自动提交。
