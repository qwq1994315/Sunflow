# AGENTS.md — CRM 业务包 · 全局宪法

> 本文件是 Agent 消费本规格库时的**唯一全局约束来源**。任何模块实现与本文件冲突时，以本文件为准。
> 源文档：《[需求分析文档](../docs/需求分析文档.md)》与《[架构设计文档](../docs/架构设计文档.md)》。本规格库是从它们派生的机器可执行形态。需求与架构口径以上位文档为准；本文件与上位文档冲突时，以上位文档为准。

## 0. 系统定位（一段话）

BOT 是宿主 AI 工作台（已有平台，提供 Agent 运行时 / 模型网关 / 知识库 / 记忆层 / 飞书连接器 / 统一身份）。
本系统是挂在 BOT 上的 **CRM 业务包**（命名空间 `crm.`），一期只做一件事：
**用户登录 → 看队列 → 点一条待办/池/起点 → 进入办理页（看板 + 表单 + AI 草稿）→ 人确认 → 提交写回 CRM。**
一期**没有对话入口、没有意图识别**，所有入口都是带明确标识的卡片点选。

## 1. 架构分层与依赖方向

```
L1 交互层   BOT 内 CRM 工作台 / 办理页（HTTP + SSE）
L2 编排层   公共编排服务（非 Agent，纯代码查表）/ 3 个专业 Agent 实例 / FlowState
L3 配置层   任务技能（Routine：表单结构+AI语义）/ Playbook / Persona 参数（10 份）
L4 能力层   MCP 能力墙 / Skill 注册表
L5 CRM 基座 业务事实 / SOP 状态机 / 权限体系（唯一事实写入方）
L0 宿主平台 BOT（已有）：Agent 运行时、模型网关、知识库、记忆层、飞书连接器、统一身份
```

依赖规则（违反即架构缺陷）：
- **DEP-1** 只允许上层依赖下层，禁止反向；CRM 基座不得回调编排层。
- **DEP-2** 编排层与 Skill 访问外部世界只能经过 MCP；专业 Agent 直连 CRM / 飞书 / 知识库一律不允许。
- **DEP-3** 一次任务执行只对应一个 FlowState；公共编排与专业 Agent 通过它交换数据，不互相传参。
- **DEP-4** CRM 各层可依赖 BOT 平台层；BOT 平台层不得反向依赖 CRM 业务逻辑，也不得感知 CRM 字段与状态。

## 2. 公共编排服务职责边界（**不是 Agent**）

编排是系统能力，由程序实现，**不调用模型做路由**。做三件事：**维护 FlowState；按 task_key 查表路由（TASK_NODE / owner_role / NODE_GATE）；仲裁（重试/降级/转人工）。**

四条禁令：
- **OR-NO-1** 编排上下文不得放全量事实，只持 `project_id / task_key / node / role / run_id`。全量事实由 MCP 直连专业 Agent。
- **OR-NO-2** 编排不产出任何字段值，所有 fills 由专业 Agent 或 Skill 产出。
- **OR-NO-3** 编排不做权限判定，权限只在 MCP 校验。
- **OR-NO-4** 不调用模型做路由 / 意图识别（三条入口都带标识，纯查表）；模型调用仅允许用于失败态人话解释，且可选。

**为什么不是 Agent**：节点判定、任务归属、门禁比对都是 O(1) 查表。交给模型等于把查表换成一次 LLM 往返——收益为零，风险是「同一任务两次打开进了不同节点」，且直接打穿 P95 指标。编排服务不计入 Agent 数量。

## 3. 三个专业 Agent × 任务技能 × Persona 参数

**Agent 服务任务，不服务人。** 划分依据是「职责、知识范围、工具范围、质量标准」四项同时不同：

| Agent | 主办任务 | 数量 |
|---|---|---|
| **A1 项目推进** | `lead` `convert` `ic.submit` `ic.review` `quote.sign` `survey.assign` `survey.accept` `survey.result` `survey.dd` `assess.assign` `assess.material` `assess.tech` `assess.decision` `assess.approve` `contract.sign` `closing.sign` | 16 |
| **A2 方案与测算** | `quote.claim` `quote.generate` `assess.solution` | 3 |
| **A3 合规** | `assess.legal` `assess.finance` | 2 |

三层构成，缺一不可：

- **专业 Agent（3 个）**：决定谁能办这类任务、用什么工具、什么知识范围、什么质量标准。
- **任务技能 / Routine（21 份）**：决定这个任务要什么字段、什么校验、输出什么形态。
- **Persona 参数（10 份）**：决定同一任务下不同岗位**看板先看什么**、措辞偏好。**Persona 不是 Agent，不改变任务归属与工具范围。**

运行时 = 专业 Agent + Routine(task_key) + Persona(role)。

| 约束 | 内容 | 违反处理 |
|---|---|---|
| **SA-1 只填声明的字段** | 只能对 Routine 中 `writable=true` 的字段产出候选值；`decision` 字段仅持审批权角色可产出 | 丢弃，记 `schema_violation` |
| **SA-2 只用挂载的 Skill** | 只能调用该任务技能声明的工具，且只写入声明了 `compute_by` 的字段 | 拒绝，记 `action_rejected` |
| **SA-3 不改结构** | 字段集合、分组、顺序、必填一律来自 Routine | 丢弃，记 `schema_violation` |
| **SA-4 不改归属** | 任务默认主办由任务注册表决定，Agent 不得自行改派或跳过前置条件 | 拒绝，记 `handoff_rejected` |

审核/指派/生成不是独立能力：审核 = `decision` 单选字段；指派 = 人员选择器字段；生成 = 值为文档的 `skill_call` 字段。专业 Agent 永远只做一件事：**向声明的字段产出候选值。**

## 4. 三套产物分离

| 产物 | 谁产出 | 结构来源 | 模型能改结构 | 落库 |
|---|---|---|---|---|
| 任务表单 | 前端按 Routine 渲染 | Routine | 绝对不能 | 提交后 |
| 上下文看板 | 专业 Agent 筛选 | 全量事实 + Routine view_spec | 只能选不能造 | 否（只读） |
| 字段草稿 | 专业 Agent 提取 / Skill 计算 | Routine 字段规则 | 只能填值 | 确认后 |

- **P-1** 看板与表单互不影响；同一任务换角色办，表单结构完全一致，只有看板关注项不同。
- **P-2** 看板字段必须带 `source_ref`（缺值字段除外），用户可「查看全部字段」。

## 5. 权限模型（唯一入口 MCP）

三层权限全部在 MCP 判定，公共编排不预校验、前端不旁路、专业 Agent 拿到的已是过滤后数据：
- **功能权限**：能否操作（认领/提交/审批）→ 越权返回 403。
- **数据权限**：能看哪几条 → 不返回该条。
- **字段权限**：能看哪几个字段 → 字段不出现在响应体，也无空占位。
- **PERM-1 无权即不可见，不是置灰。**

## 6. 全局不变量（所有模块必须满足）

- **INV-1 单一事实源**：CRM 基座是业务事实唯一写入方；Agent 只产出候选值；附件原件只存 CRM，BOT 知识库只做解析/切片/索引。
- **INV-2 幂等**：所有写操作（创建起点、认领、提交、Skill 调用）必须带 `idempotency_key`；同键重放返回首次结果。
- **INV-3 溯源**：每个 AI 产出值必须带 `source_ref`（`real` 有原文摘录 / `infer` 只有依据）；无溯源的值一律作废。
- **INV-4 不落库**：原始音频、群消息原文、模型完整输入输出、凭证不进任何持久存储（详见 `domain/memory-policy.yaml`）。
- **INV-5 会话快照**：进入任务时快照 Routine 版本（`config_version` 写入 FlowState），进行中会话不跟随配置热更新。
- **INV-6 降级原则**：任何单点失败不得导致整页白屏，也不得导致错误数据被提交（降级矩阵见 `domain/degradation.yaml`）。
- **INV-7 事务边界**：以「单个子任务的一次提交」为事务，部分字段失败即整体失败，不做部分成功。

## 7. 宿主平台五条约定（挂载前置条件）

1. **NS**：Agent / Persona / Routine / Skill / 知识空间 / 事件名全部以 `crm.` 前缀注册。
2. **KB 隔离**：项目向量空间 `crm.project.{project_id}`；检索强制 `project_id` 过滤；禁止跨业务、跨项目召回。
3. **记忆归属**：只写任务会话记忆（主键 `task_key`）；情景记忆只写摘要；组织记忆不启用。
4. **身份透传**：BOT 登录态 → `auth.exchange` 换 `crm_user_id` + 角色集合；角色集合以 CRM 返回为准；两侧 user_id 有映射表；`bot_token` 不透传给任何下游。
5. **失败隔离**：CRM 业务包异常不得影响 BOT 其他业务；平台调用一律带超时与降级，不阻塞工作台首屏。

## 8. 术语表（规格库内统一口径）

| 术语 | 定义 |
|---|---|
| 确权事实 | 已落库、有责任人与变更历史的项目数据；AI 只读，只能产出候选值 |
| Routine | 一个任务的结构定义：分组/字段/校验/AI 语义；表单结构唯一来源 |
| 公共编排服务 | 维护 FlowState、按 task_key 查表路由、仲裁失败。**不是 Agent**，不调用模型做路由 |
| 专业 Agent | A1 项目推进 / A2 方案与测算 / A3 合规。按专业能力域划分，决定工具范围与质量标准，共 3 个 |
| Persona | 岗位视角参数（10 份）：看板关注倾向 + 措辞偏好。**不是 Agent**，不改变任务归属与表单结构 |
| fill_strategy | 字段值来源声明，四选一：`fact_confirm` / `ai_extract` / `skill_call` / `manual`（见 `domain/field-strategies.yaml`） |
| Fill | 一次字段候选填充：值 + 档位 + source_ref + 确认状态 |
| 上下文看板 | 专业 Agent 从全量事实筛出的 ≤ max_items 个字段，只读，不回写表单 |
| FlowState | 一次任务执行的状态容器，主键 task_key（Schema 见 `contracts/flowstate.schema.json`） |
| 任务池 / SOP 起点 | 同一任务模型的常驻视图（`source=pool|start`），认领/发起后转普通待办（`source=assigned`） |
| 溯源档位 | `real`（有原文连续片段）/ `infer`（仅依据）/ `manual`（人工改）/ `none`（未填） |

## 9. 规格库导航

| 目录 | 内容 | 何时读 |
|---|---|---|
| `contracts/` | 全部接口与数据结构的 JSON Schema | 实现任何接口/数据结构前 |
| `domain/` | 规则即数据：角色、任务目录、状态机、权限、字段策略、冲突规则、错误码、事件 | 实现任何业务判断前 |
| `modules/` | 每模块一份：职责 / 接口 / 编号规则 / 边界 case / 验收引用 | 实现该模块前，一次只吃一份 |
| `acceptance/` | given/when/then 验收用例，按域分文件 | 实现完成后自验 |

**消费方式建议**：先读本文件 → 按模块逐个实现（每模块连同其引用的 contract/domain 文件一起喂给 Agent）→ 完成后跑该模块引用的 acceptance 用例。
