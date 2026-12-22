---
id: MOD-05
name: 任务会话（FlowState）
layer: L2 编排层
contracts: [contracts/flowstate.schema.json]
domain: [domain/state-machine.yaml, domain/memory-policy.yaml]
acceptance: [AC-X-08]
prd_requirements: [DC-2.5]
---

# MOD-05 · 任务会话（FlowState）

## 职责
承载一次任务执行的全部中间态。一次任务执行只有一个 FlowState；主/子 Agent 通过它交换数据，不互相传参（AGENTS.md DEP-3）。

## 规则
- **MOD-05-R1** 写入方固定：`project_id/task_key/node/role/config_version` 主 Agent 写；`facts` 子 Agent 写（MCP 返回）；`fills` 子 Agent/Skill 写；`node_status` 主 Agent 写；`events` 全链路 append-only。
- **MOD-05-R2** 进入任务时快照 `config_version`；进行中会话不跟随 Routine 热更新。
- **MOD-05-R3** 主 Agent 只持元信息（`project_id/task_key/node/role/session_id`），不读 `facts` 内容（AGENTS.md MA-NO-1）。
- **MOD-05-R4** 单点中断：保存快照等待用户确认；恢复按 `interrupt_id` 回填。
- **MOD-05-R5** 并行支线中断：恢复必须用 `{interrupt_id: answer}` 映射，禁止一次性提交全部答案。
- **MOD-05-R6** 并行汇合：下游任务所有前驱完成才可执行；汇合守卫在下游任务入口，不放分支上。
- **MOD-05-R7** 快照保留 7 天；超时重新进入任务，不恢复旧草稿（避免写入过期事实）。
- **MOD-05-R8** FlowState 全部可序列化；会话结束即清（工作记忆，domain/memory-policy.yaml）。

## 边界与异常
| case | behavior |
|---|---|
| 会话过期后重新登录 | 从快照恢复：保留草稿，回到同一分组同一滚动位置 |
| 第二人进入同一任务 | 只读 + 「X 正在办理」（MOD-04-R7） |
| 快照超 7 天 | 丢弃，重新进入任务，不提示恢复 |

## 验收
- 中断后换设备恢复，fills 与确认状态完整。
- 并行支线各自中断后，逐个恢复互不串答案。

## 不做
- 不做跨任务共享的 FlowState；不做 FlowState 的长期归档（办结后只留情景记忆摘要）。
