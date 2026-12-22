---
id: MOD-01
name: 身份换取与角色装载
layer: L4 能力层（MCP）
contracts: [contracts/auth-exchange.schema.json]
domain: [domain/roles.yaml, domain/error-codes.yaml]
acceptance: [AC-X-01, AC-X-02]
prd_requirements: [FR-3.1.1, FR-3.2.1]
---

# MOD-01 · 身份换取与角色装载

## 职责
把 BOT 登录态换成 CRM 用户上下文（`crm_user_id` + 角色集合 + 权限码）。CRM 不做登录、不实现账号体系、不做密码与 SSO 回调。

## 规则
- **MOD-01-R1** 身份映射是硬门槛：`bot_user_id ↔ crm_user_id` 映射表由 CRM 侧维护；映射不到直接拒绝，不允许以空角色或降级身份放行。
- **MOD-01-R2** `roles` 是数组；所有下游接口按集合判断，不按单值。
- **MOD-01-R3** 权限码与角色的映射由 CRM 侧维护，本产品不自建映射表（避免双源）。
- **MOD-01-R4** 换取结果在 BOT 侧缓存，TTL 300 秒；过期前重新换取。
- **MOD-01-R5** `bot_token` 不透传给任何下游接口；下游请求只带 `crm_user_id`。

## 边界与异常
| case | behavior | error |
|---|---|---|
| BOT 账号未映射 | 提示「你的 BOT 账号尚未开通 CRM 权限，请联系管理员」，不进入队列 | WS_403 |
| Auth 超时 >3s | 工作台只读骨架态 + 顶部「身份校验超时，点击重试」，不展示任何业务数据 | — |
| bot_token 过期 | 走 BOT 重新登录，保留 `project_id + task_key`，登录后回原任务 | WS_401 |
| roles 为空 | 显示「未分配角色」，不进入队列 | — |

## 验收
- 单角色、双角色账号各登录一次，`roles` 数组正确、权限码并集正确。
- 抓包确认：下游请求里只有 `crm_user_id`，不出现 `bot_token`。
- 删除映射后登录被拒且提示明确。
- token 过期重登后回到原任务同一节点。

## 不做
- 不做登录页、不做账号体系、不做 SSO。
