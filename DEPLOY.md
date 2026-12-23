# SunFlow 服务器部署说明

AI-Native CRM 作品集的可上线交付物。架构是 **FastAPI 单体 + 原生前端 + 两个 Agent + SQLite**，
由 `docker-compose.yml` 编排 `app`（应用）与 `nginx`（反向代理）两个服务，Nginx 只暴露 80 端口。

```
访问者 → Nginx:80 → app:8766 → FastAPI（页面 / 接口同源）
                          ├─ 百炼 qwen-plus（真实模型，出站 HTTPS）
                          └─ SQLite /app/data/sunflow.db（具名卷 sunflow-data）
```

## 一、前置条件

服务器需安装 Docker 与 Compose 插件（`docker compose version` 可用），并放行 80 端口。
出站需能访问 `dashscope.aliyuncs.com`（百炼北京地域）。

国内云服务器（腾讯云/阿里云等）通常连不上 GitHub 与 Docker Hub：需配置腾讯云镜像加速、
容器内 pip 国内源，并把代码送达方式换成本地打包上传。已实测的适配步骤见
[`deploy/README.md`](deploy/README.md)「四·补充」。

**不想用域名时**：可用 `docker-compose.ip.yml` 走 IP + 端口直连（`http://<公网IP>:8766/`），
无需 DNS 与证书，但需在云控制台放行 TCP 8766 入站。见 `deploy/README.md` 第零节。

**作品集正式入口（推荐）**：`https://helen-better.top/sunflow/` → 直接进 `/home/ism`，
复用主站域名与证书、无需 DNS/安全组/口令、任何设备点击即达；由
`deploy/nginx-sunflow-locations.conf` 以 `include` 方式接入主站 443 server。
详见 `deploy/README.md` 首节。

## 二、一键部署

```bash
git clone https://github.com/qwq1994315/Sunflow.git
cd Sunflow
cp .env.example .env
vim .env          # 必填下面三项
docker compose up -d --build
docker compose ps
curl http://127.0.0.1/healthz
```

`.env` 中**必填**：

| 变量 | 说明 |
|---|---|
| `SUNFLOW_LLM_API_KEY` | 百炼 API Key（或 `DASHSCOPE_API_KEY`，二选一） |
| `SUNFLOW_ACCESS_TOKEN` | 作品集访问口令，**务必设置**，否则任何人都能消耗你的 token |
| `SUNFLOW_LLM_BASE_URL` | 默认 `https://dashscope.aliyuncs.com/compatible-mode/v1`（北京）；新加坡地域改 `dashscope-intl.aliyuncs.com` |

`.env` 已在 `.gitignore` 与 `.dockerignore` 中排除，**不会进仓库也不会进镜像**；容器通过 `env_file` 注入。

> **已有 Nginx / 域名的服务器请用另一种形态**：若服务器 80/443 已被占用（例如作品集主站），
> 不要跑上面的 `docker-compose.yml`（它会再起一个 nginx 抢 80），改用
> `docker-compose.host.yml` + `deploy/nginx-sunflow.conf`：应用只绑 `127.0.0.1:8766`，
> 由宿主机 Nginx 反代并终结 TLS。完整步骤与一键脚本见 [`deploy/README.md`](deploy/README.md)。

## 三、访问控制与配额

- 设置 `SUNFLOW_ACCESS_TOKEN` 后，首次访问自动跳 `/unlock`，输入口令换取 30 天 HttpOnly cookie。
  白名单：`/healthz`、`/unlock`、`/api/unlock`、`/static/*`。
- `/api/agent/*` 的对话与预填接口受两层保护：
  - Nginx：`limit_req zone=sf_agent rate=10r/m burst=5`（见 `nginx/default.conf`）
  - 应用层：`SUNFLOW_AGENT_RPM=10`（每 IP 每分钟）、`SUNFLOW_AGENT_DAILY_CAP=200`（全站每日），超限返回 429。
- 计数落 SQLite，重启不丢；`/healthz` 的 `security` 段可查看当前阈值。

## 四、数据持久化与备份

`SUNFLOW_DB_PATH=/app/data/sunflow.db` 由 compose 注入，落在具名卷 `sunflow-data`。
持久化内容：Agent 审计轨迹、Skill 调用审计、对话消息、限流事件。**业务主数据仍是内置静态数据集**（见下方「已知边界」）。

```bash
# 备份
docker compose stop app
docker run --rm -v Sunflow_sunflow-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/sunflow-data.tar.gz -C /data .
docker compose start app

# 查看统计
curl -s http://127.0.0.1/healthz | python3 -m json.tool
```

卷名可用 `docker volume ls | grep sunflow` 确认（Compose 会加项目名前缀）。

## 五、常用运维

```bash
docker compose logs -f app          # 应用日志
docker compose logs -f nginx        # 访问日志
docker compose restart app         # 重启应用
docker compose down                # 下线（数据卷保留）
git pull && docker compose up -d --build   # 升级：重新构建，数据卷不动
```

## 六、HTTPS（建议）

当前 Nginx 只监听 80。若已有域名，推荐两种方式之一：
1. 在云厂商负载均衡 / CDN 上终结 TLS，回源到 80；
2. 在服务器上加 certbot，把 443 与证书挂载补进 `nginx/default.conf` 与 compose 的 ports。

**服务器已有 certbot + 域名体系时**（例如 `helen-better.top`）：直接用 `deploy/setup.sh`，
它会用 webroot 方式单独签子域名证书、安装带 TLS 的 server block，并复用已有 certbot 续期 timer，
不触碰主站配置。详见 [`deploy/README.md`](deploy/README.md)。

## 七、本地开发（不用 Docker）

```bash
pip install -r requirements.txt
pip install --no-deps -e .
cp .env.example .env        # 填 SUNFLOW_LLM_API_KEY
python3 -m sunflow.server --port 8766
```

本地默认不设 `SUNFLOW_ACCESS_TOKEN` 与 `SUNFLOW_DB_PATH`，即「开放访问 + 内存审计」，
方便调试且回归测试保持零 token。回归测试：

```bash
python3 -m tests.test_flow
python3 -m tests.test_agent
python3 -m tests.test_deploy
python3 -m sunflow.cli demo
```

## 八、部署验证清单

| 检查 | 期望 |
|---|---|
| `curl /healthz` | `ok: true`，`db.enabled: true`，`llm.api_key_set: true` |
| 浏览器访问 `/` | 跳出口令页，输入口令后进入 |
| `/home/ism` 点「问 CRM AI」 | 回答来自工作 Agent，气泡带 `audit_id` |
| 办理页右栏输入任意句子 | 回答来自模型，不再是脚本模板 |
| 点字段「原文 / 来源」 | 展示预填逻辑 + 来源两层，标注 SOP Agent |
| 重启容器后 `/api/skills/audit` | 历史审计仍在（SQLite 生效） |
| 连续快速调用 Agent | 第 11 次返回 429 |

## 九、已知边界

- **业务数据不是数据库**：项目本体是「产品思考验证工程」，`sunflow/data/*.py` 是内置静态数据集，
  会话状态在 `MemorySaver`（进程内存）。本次持久化覆盖的是审计、对话与限流计数，
  不含 CRM 业务表的增删改。如需真业务库，下一步应把 `sunflow/data/crm_api.py` 的数据源替换为 DB 实现。
- `crm_api.enabled()` 支持 `SUNFLOW_DATA_SOURCE=api` 切到远端研发 REST 接口（默认关闭），
  那是内网地址 `10.0.54.253:30023`，公网服务器不可达，别在部署时打开。
- 单进程 uvicorn + SQLite 足够支撑作品集访问量；若要多 worker，需把限流与会话状态迁到共享存储。
