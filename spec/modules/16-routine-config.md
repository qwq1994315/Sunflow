---
id: MOD-16
name: Routine 配置与发布（配置层）
layer: L3 配置层
contracts: [contracts/routine.schema.json]
domain: [domain/routine-validation.yaml, domain/roles.yaml, domain/tasks.yaml]
acceptance: [AC-V-05]
prd_requirements: [FR-3.4.1, FR-3.4.2, FR-3.4.3, FR-3.4.4, DC-2.6]
---

# MOD-16 · Routine 配置与发布

## 职责
Routine 是「任务规格」的唯一载体：物理上在配置层，逻辑上是 CRM 与 Agent 之间的**防腐层**——读 CRM 字段定义，补上 AI 语义（同义词/可提取来源/关键决策标记/权威源），交给 Agent；不修改 CRM 元数据模型，AI 语义不回写 CRM。

## 规则
- **MOD-16-R1** Schema 必须符合 `contracts/routine.schema.json`；发布前必须通过 `domain/routine-validation.yaml` 全部 11 条规则。
- **MOD-16-R2** AI 语义四件套（`synonyms` / `sources` / `key_decision` / `authority_role`）只存在于 Routine，不回写 CRM。
- **MOD-16-R3** 版本格式 `routine-YYYY.NN`；`synonyms` 变更 = minor；`key_decision`/`authority_role`/字段删除/分组重排/门禁调整 = major。
- **MOD-16-R4** major 变更走新任务：已开启任务按 `config_version` 快照办完，新任务用新版本，禁止中途切换。
- **MOD-16-R5** 灰度顺序：草稿 → 内部测试角色（1 账号）→ 单角色全量 → 全角色；每级至少 1 个工作日。
- **MOD-16-R6** 保留最近 5 个版本；回滚只影响新会话；支持按账号维度指定版本。
- **MOD-16-R7** 发布后 5 分钟内错误率突增 → 自动熔断回上一版本并告警。
- **MOD-16-R8** 每次发布记录：变更字段清单、影响 task_key、发布人、回滚点。

## 配置加载三种读法（不能混用）
| 内容 | 读取方式 | 缓存 | 理由 |
|---|---|---|---|
| SOP 结构定义（阶段/任务/门禁/字段清单） | 启动加载一次，进程内常驻 | 进程级，版本号变更热重载 | 月级变更，详情页读几十次 |
| 任务实例状态 | 每次实时读 | 无 | 会被他人办结，缓存必错 |
| Routine AI 语义 | 进入任务读一次，会话内快照 | 会话级 | 改配置不影响进行中会话 |

## 验收
- 附录样例 Routine（`spec/examples/routine-survey.dd.json`）通过校验器。
- 故意删掉一个字段的分组归属，发布被拒并指出字段名。
- 灰度期间测试账号看到新字段，其他账号看不到；回滚后新任务恢复旧结构，已开启任务不受影响。

## 不做
- 不在 Routine 里写 Prompt 全文；不让模型修改 Routine。
