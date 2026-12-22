---
id: MOD-03
name: 三条入口分支（起点 / 抢单 / 常规）
layer: L1 交互层 → L2 编排层
contracts: [contracts/pool-claim.schema.json, contracts/task-status.schema.json]
domain: [domain/tasks.yaml, domain/state-machine.yaml]
acceptance: [AC-X-04, AC-X-06]
prd_requirements: [FR-3.2.3, FR-3.3.3]
---

# MOD-03 · 三条入口分支

## 职责
三条入口汇入同一个办理页路由 `/task/{project_id}/{task_key}`，输出统一三元组 `{task_key, project_id, node}`。**三条入口都不经过意图识别**，都带明确标识。

## 分支定义
| 分支 | 入口 | 入参 | 前置动作 |
|---|---|---|---|
| A 起点 | 起点条目点击 | `start_key` | `crm.entry.start` 创建项目/任务实例；幂等键 = `user_id + start_key + 客户端请求 ID` |
| B 抢单 | 池条目「认领」 | `pool_item_id` | `crm.pool.claim`；成功后待办区新增该条 → 直接跳转办理页 |
| C 常规 | 待办条目点击 | `task_key` | 无 |

## 规则
- **MOD-03-R1** 起点也是标准 SOP 任务：`start_key` 对应 Routine 中完整任务定义，表单结构与分组由 Routine 决定，前端不允许临时拼字段。
- **MOD-03-R2** 起点创建必须带幂等键；同键命中返回同一个 `task_key`，不新建项目。
- **MOD-03-R3** 认领三件事同时成立：生成待办 + 跳转办理页 + 列表后台刷新（不阻塞跳转）。
- **MOD-03-R4** 三条入口的请求链路中不出现模型调用（验收时检查网关日志）。

## 边界与异常
| case | behavior |
|---|---|
| 起点创建失败 | 不进办理页，提示失败原因，留在队列可重试 |
| 起点连点两次 | 幂等键命中，返回同一 task_key |
| 认领冲突 | 409 + 「已被 X 认领」+ 刷新池 |
| 认领成功但跳转失败 | 提示「已认领，待办已生成」+ 进入按钮；不重复认领 |
| 常规任务已失效 | 按 task.status 拦截，回队列 |

## 验收
- 点「录入线索」后，办理页分组/顺序/必填与 Routine 逐字段一致。
- 双击「录入线索」只创建一个项目。
- 认领后 3 秒内待办区出现该条，且当前页已是该任务办理页。

## 不做
- 不做对话式发起（二期再评估）；不做自然语言任务描述解析。
