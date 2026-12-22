# CRM 业务包 · Agent 可执行规格库

由《[需求分析文档](../docs/需求分析文档.md)》与《[架构设计文档](../docs/架构设计文档.md)》**派生**的机器可执行规格。

**上位文档是需求权威源，本规格库是派生文档。** 需求分析回答「做什么、怎样验收」，架构设计回答「组件、Agent、交接边界」，本库回答「怎么实现、接口长什么样、哪条规则可断言」。实现偏离上位文档即为缺陷；本库若发现上位文档缺失或矛盾，应提 issue 回写，不得就地自行决定。

追溯链：`F1–F6` / `AC-01–12`（需求）→ `A1–A3` / `MOD-xx`（架构与实现）→ `AC-X-01` 等（细粒度用例）。

## 目录

| 目录 | 内容 | 形态 |
|---|---|---|
| `AGENTS.md` | 全局宪法：分层、禁令、不变量、术语 | Markdown，先读 |
| `contracts/` | 接口与数据结构 | JSON Schema + mcp-tools.yaml |
| `domain/` | 规则即数据：角色/任务/状态机/权限/字段策略/冲突/错误码/事件/降级 | YAML |
| `modules/` | 16 份模块规格：职责 / 编号规则 / 边界 case / 验收引用 / 不做 | Markdown + YAML frontmatter |
| `acceptance/` | 40 条验收用例，given/when/then，按域分文件 | YAML |
| `examples/` | 完整 Routine 样例（survey.dd 尽调收资） | JSON |

## 与 PRD 的追溯

两份文档通过三层编号互相定位，改任何一边都必须同步另一边：

| 层 | 位置 | 说明 |
|---|---|---|
| 需求 | PRD 正文 | 每条需求标注 `FR-x.y.z` / `NFR-x.y` / `DC-x.y`，编号即章节号 |
| 追溯矩阵 | PRD 附录 G | 需求 → 优先级 → 验收用例 → 实现模块，一张表全览 |
| 实现 | 本库模块 frontmatter | `prd_requirements: [FR-3.3.2]` 指回 PRD 需求编号 |

改 PRD 的某条需求 → 查附录 G 找到实现模块 → 改对应 `modules/MOD-xx.md` 与 `acceptance/`。反向：改本库任何模块，先确认其 `prd_requirements` 是否允许该改动。

## 给 Agent 的消费方式

1. 先读 `AGENTS.md`（全局约束，所有模块共享）。
2. 实现模块 N 时，只喂：`AGENTS.md` + `modules/N-*.md` + 其 frontmatter 引用的 `contracts/` 与 `domain/` 文件。
3. 实现完成后，用 `acceptance/` 中该模块引用的用例自验；用例的 `refs` 字段标注了规则出处。

## 口径规则

- 契约冲突时以 `contracts/` 的 JSON Schema 为准。
- 业务规则冲突时以 `domain/` 的 YAML 数据为准。
- **本规格库与 PRD 冲突时，以 PRD 为准**——PRD 是需求权威源，本库是它的实现派生。本库只能补充 PRD 未写的实现细节，不能改变 PRD 已定的需求、边界与验收口径。
- 数字口径（精度/单位/阈值）只允许出现在 `domain/*.yaml`，不允许硬编码在模块实现里。
