---
id: MOD-02
name: 处理队列
layer: L1 交互层 + L4（MCP 取数）
contracts: [contracts/queue-list.schema.json]
domain: [domain/roles.yaml, domain/tasks.yaml, domain/state-machine.yaml]
acceptance: [AC-X-01, AC-X-02, AC-X-03, AC-X-10]
prd_requirements: [FR-3.2.2, FR-3.3.1]
---

# MOD-02 · 处理队列

## 职责
渲染三类条目：`todo`（已派发本人）/ `pool`（角色常驻任务池）/ `start`（角色常驻可发起起点）。三类共用同一任务模型，`kind` 与任务 `source` 一一对应（todo↔assigned、pool↔pool、start↔start）。

## 规则
- **MOD-02-R1** 一级页签只有业务域（全部 / CRM / 供应链）；「待认领」「可发起」是条目属性，不是导航层级，禁止做成二级页签。
- **MOD-02-R2** 排序：`urgent` 降序 → `due_at` 升序 → pool 按池内最早到期 → start 固定置底。
- **MOD-02-R3** 分页：默认 20 条滚动加载；pool 与 start 各自独立分页，不占用待办配额。
- **MOD-02-R4** pool/start 未配置权限 = 整块不返回、不渲染（无空状态占位）。
- **MOD-02-R5** 只返回 `status=待办` 的任务；`auto` 类型任务（`quote.claim` 等）不出现在人工待办。
- **MOD-02-R6** 三类条目都为空时显示空状态：「今天没有待办。你可以发起一条新线索，或去看看待认领任务。」
- **MOD-02-R7** 部分失败隔离：任一区块接口失败只影响该区块（错误条+重试），其余区块正常渲染；全部失败时整页骨架屏+统一重试，保留页签。

## 边界与异常
| case | behavior |
|---|---|
| 条目点击前已被他人办结 | 进入时按 MOD-04/task.status 拦截，返回队列提示「该任务已由 X 于 HH:MM 办结」 |
| 池条目被他人抢先认领 | 认领返回 409，条目从列表移除，提示「已被 X 认领」 |
| WS_503 | 返回缓存快照（≤5 分钟）+ `stale=true`，前端顶部显示「数据可能不是最新」 |

## 验收
- 角色无池权限时 pool 条目数为 0 且无空区块。
- 任一接口 mock 500，其余两个区块正常渲染。
- 认领后条目立即从池移除，待办区顶部出现「刚认领」标记的新条目。

## 不做
- 不做自然语言搜索队列；不做角色 Tab（多角色按条目去重合并）。
