# 接入 helen-better.top 作品集服务器

把 SunFlow 作为作品集的一个线上项目挂到已有服务器与域名体系下，**不动主站**。

## ★ 正式形态（已上线）：挂在 helen-better.top 域名下

作品集链接填 **`https://helen-better.top/sunflow/`** → 301 → `/home/ism`（WiseGlow 工作台）。

- 复用主站域名与 Let's Encrypt 证书 → HTTPS 小锁，**无「不是私密连接」警告**
- 443 本就对所有 IP 放行 → 面试官任何设备点击即达，无需 DNS、安全组、certbot 操作
- 已去掉访问口令（`.env` 中 `SUNFLOW_ACCESS_TOKEN=` 置空），点开直接看，**不弹解锁页**
- 保留应用层限流：每 IP 10 次/分、全站 200 次/日，防止被刷百炼 token

实现：`deploy/nginx-sunflow-locations.conf` 由主站 `personalWeb.conf` 的 443 server block 内
一行 `include /etc/nginx/snippets/sunflow-locations.conf;` 引入，按前缀把
`/api/ /static/ /home/ /role/ /probe` 及 `/unlock /healthz /calc /app /ainative2` 反代到
`127.0.0.1:8766`；主站原有 `location /` 与 `/assets/` 不受影响。

```bash
sudo mkdir -p /etc/nginx/snippets
sudo cp /opt/sunflow/deploy/nginx-sunflow-locations.conf /etc/nginx/snippets/
# 在 /etc/nginx/conf.d/personalWeb.conf 的 443 server block 内加一行：
#     include /etc/nginx/snippets/sunflow-locations.conf;
sudo nginx -t && sudo systemctl reload nginx
# 去口令：.env 中 SUNFLOW_ACCESS_TOKEN= 置空后重建容器
cd /opt/sunflow && docker compose -f docker-compose.ip.yml up -d
```

作品集首页加卡片见第五节，`href` 填 `/sunflow/`。

## 零、最简形态：IP + 端口（无需域名 / DNS / 证书）

不想动 DNSPod、不想签证书时，直接用 `docker-compose.ip.yml`：容器绑 `0.0.0.0:8766`，
访问 `http://49.232.60.103:8766/`，首次自动跳 `/unlock` 输入 `SUNFLOW_ACCESS_TOKEN`。
不改 Nginx 配置、不影响主站；应用层自带口令 + 10 RPM / 每日 200 次限流。

```bash
cd /opt/sunflow
docker compose -f docker-compose.ip.yml up -d --build
curl http://49.232.60.103:8766/healthz
```

**唯一前提**：腾讯云控制台放行 TCP 8766 入站（默认只放行 22 / 80 / 443 / ICMP，
这一步在云控制台，服务器内部 `ufw`/`iptables` 改不了）。
控制台 → 轻量应用服务器（或 CVM）→ 选中实例 → 「防火墙」/「安全组」→ 添加入站规则
→ 协议 TCP、端口 `8766`、来源 `0.0.0.0/0`（或只填自己的公网 IP）→ 保存，立即生效。

数据卷与子域名方案共用 `sunflow_sunflow-data`，两种形态切换不丢审计数据。
注意：HTTP 明文传口令，作品集场景可接受；下面的子域名方案提供 HTTPS。

### 兜底：控制台未放行 8766 时也能对所有 IP 开放

`deploy/nginx-sunflow-ip.conf` 复用**已放行的 443**，按 `Host = 公网 IP` 反代到 `127.0.0.1:8766`，
无需动云控制台、无需 DNS、不改主站配置（只新增一个 conf 文件）：

```bash
sudo cp /opt/sunflow/deploy/nginx-sunflow-ip.conf /etc/nginx/conf.d/sunflow-ip.conf
sudo nginx -t && sudo systemctl reload nginx
```

访问 `https://49.232.60.103/`，输入同一口令。证书沿用主站的 `helen-better.top`，
浏览器会提示域名不匹配，点「高级 → 继续」即可（这是复用 443 的唯一代价）。
主站 `https://helen-better.top/` 不受影响。控制台放行 8766 后，原
`http://49.232.60.103:8766/` 恢复且无证书警告，兜底配置可删。

## 一、现状（已探测，2026-12-22）

| 项 | 值 |
|---|---|
| 域名 / IP | `helen-better.top` / `www` → `49.232.60.103` |
| DNS | DNSPod（`elton.dnspod.net` / `pollen.dnspod.net`） |
| Web | nginx/1.28.3 (Ubuntu)，80 → 301 → 443 |
| 证书 | Let's Encrypt，SAN 仅 `helen-better.top`、`www.helen-better.top` |
| 主站 | Vite + React 静态 SPA，hash 路由 `#home / #about / #works / #contact`，作品「潮汐 / 光茧 / 引力」 |
| 端口 | 22 / 80 / 443 开放，8766 未对外开放 |
| 子域名 | `sunflow.`、`crm.`、`demo.`、`api.` 均无解析 |

关键点：主站已经占了 80/443，而且证书 SAN 不含子域名。所以**不能**直接用仓库自带的 `docker-compose.yml`（它会再起一个 nginx 抢 80），需要改用本目录的适配形态。

## 二、方案

```
访问者 → https://sunflow.helen-better.top
       → 宿主机 Nginx:443（新增 server block，certbot 单独证书）
       → 127.0.0.1:8766（Docker app 容器，仅本机可达）
       ├─ 百炼 qwen-plus（出站 HTTPS）
       └─ SQLite /app/data/sunflow.db（具名卷 sunflow-data）
```

- 子域名选择：主站是 React SPA + hash 路由，用子路径 `/sunflow/` 会让 FastAPI 需要 root_path 改造、且和 SPA fallback 冲突；子域名最干净，也和「一件独立作品」的作品集语义一致。
- 应用容器只绑 `127.0.0.1:8766`，公网无法绕过 Nginx 直接打应用。
- 证书单独签 `sunflow.helen-better.top`，不扩展主站证书（避免动到主站续期配置）；certbot 的 renew timer 会自动覆盖新证书。
- 限流 zone 用 `sfh_` 前缀，避免与已有站点同名冲突。

## 三、前置（需要你在服务器上/域名后台做）

1. **DNS**：在 DNSPod 加一条 A 记录 `sunflow` → `49.232.60.103`，等 `dig +short sunflow.helen-better.top` 能返回该 IP。
2. **服务器环境**：Docker + Compose 插件、certbot（`certbot --version`）、git、python3；Ubuntu nginx 已有。
3. **两个密钥**：百炼 API Key、作品集访问口令（口令必设，否则公网任何人都能消耗 token）。

## 四、一键部署

把本仓库克隆到服务器后执行（脚本可重复运行，已存在证书/代码会跳过或更新）：

```bash
git clone --branch sunflow https://github.com/qwq1994315/Sunflow.git /opt/sunflow
cd /opt/sunflow
export SUNFLOW_LLM_API_KEY='你的百炼 Key'
export SUNFLOW_ACCESS_TOKEN='你的作品集口令'
sudo -E bash deploy/setup.sh
```

脚本依次完成：环境检查 → DNS 预检 → 同步代码 → 生成 `.env`（权限 600，不打印密钥）→ 临时 80 配置 → certbot 签发 → 安装完整 Nginx 配置 → 构建启动容器 → 健康检查 → 公网链路验证。

手动等价步骤见根目录 `DEPLOY.md`；只是把 `docker compose up -d --build` 换成 `docker compose -f docker-compose.host.yml up -d --build`，并把 `deploy/nginx-sunflow.conf` 放到 `/etc/nginx/conf.d/sunflow.conf`。

## 四·补充：国内服务器网络适配（实测 2026-12-22）

腾讯云国内机到境外源不通，直接跑「git clone + docker build」会卡死。实测连通性：

| 目标 | 结果 |
|---|---|
| `github.com`（git ls-remote） | 30s 超时 |
| `registry-1.docker.io` / `auth.docker.io` | 8s / 12s 超时 |
| `mirror.ccs.tencentyun.com`（腾讯云内网镜像） | 200 / 0.017s |
| `mirrors.cloud.tencent.com/pypi/simple` | 200 / 0.83s |
| `dashscope.aliyuncs.com` | 401（需 key）/ 0.04s |

已做三处适配，**服务器构建形态不变**：

1. **镜像加速**：`/etc/docker/daemon.json` → `{"registry-mirrors": ["https://mirror.ccs.tencentyun.com"]}`，`systemctl restart docker`。`python:3.11-slim` 可正常拉取。
2. **容器内 pip 源**：`Dockerfile` 加 `ENV PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple`（覆盖 build isolation），锁定版本在该源均已确认存在。
3. **代码送达改为本地打包上传**：`setup.sh` 第 2 步会检测 `REPO_DIR` 下是否已有 `docker-compose.host.yml` + `sunflow/`，有则走「离线模式」不再访问 GitHub。制作与上传：

```bash
# 本机（macOS/Linux）
cd <本地仓库>
tar czf /tmp/sunflow-deploy.tar.gz \
  --exclude='.git' --exclude='.env' --exclude='__pycache__' \
  --exclude='*.pyc' --exclude='.pytest_cache' --exclude='*.egg-info' .
# .env 单独生成（含百炼 Key 与访问口令），权限 600，不进包
scp /tmp/sunflow-deploy.tar.gz .env ubuntu@49.232.60.103:/tmp/
# 服务器
sudo mkdir -p /opt/sunflow && sudo chown ubuntu:ubuntu /opt/sunflow
tar xzf /tmp/sunflow-deploy.tar.gz -C /opt/sunflow
cp /tmp/.env /opt/sunflow/.env && chmod 600 /opt/sunflow/.env
```

macOS `tar` 解压时的 `LIBARCHIVE.xattr.*` 警告可忽略（扩展属性，不影响文件）。

之后仍按第四节跑 `sudo -E bash deploy/setup.sh`：DNS 预检 → 离线代码 → `.env` → 临时 80 → certbot → 完整配置 → compose → 验证。

## 五、给作品集首页加入口（可选但推荐）

主站 `src` 里作品数组形如（压缩后的变量名 `ge`）：

```js
const works = [
  { src:'/works/tidal-field.webp', title:'潮汐', subtitle:'Tidal Field', hint:'移动指针或滑动，改变波浪的起伏' },
  { src:'/works/light-cocoon.webp', title:'光茧', subtitle:'Light Cocoon', hint:'移动指针或滑动，扭转光环' },
  { src:'/works/gravity.webp', title:'引力', subtitle:'Gravity', hint:'移动指针或滑动，重塑星系的旋臂' },
];
```

加一项外链作品，并在轮播的 `onItemClick` 里优先跳转：

```js
,{ src:'/works/sunflow.webp', title:'SunFlow', subtitle:'AI-Native CRM',
   hint:'点击进入 · 真实 Agent 驱动的 CRM 工作台', href:'/sunflow/' }

onItemClick: (item, n) => {
  if (works[n].href) { window.open(works[n].href, '_blank', 'noopener'); return; }
  setActive(n); dialogRef.current?.showModal();
}
```

第 4 项不会进 dialog，因此不会触发按 index 取色板的 canvas 渲染逻辑。封面图建议直接用 `/home/ism` 工作台截图裁成 1:1 存为 `/works/sunflow.webp`。

## 六、验证清单

| 检查 | 期望 |
|---|---|
| `curl -I https://helen-better.top/sunflow/` | 301 → `https://helen-better.top/home/ism` |
| 无 cookie 访问 `https://helen-better.top/home/ism` | 200，直接进工作台，无解锁页 |
| 无 cookie 访问 `https://helen-better.top/api/agent/status` | 200 |
| `curl -I https://sunflow.helen-better.top/` | 302 → `/unlock`（未解锁）或 200 |
| `curl -s https://sunflow.helen-better.top/healthz` | `ok:true`、`db.enabled:true`、`llm.api_key_set:true` |
| 解锁后访问 `/home/ism` | WiseGlow 工作台，点「问 CRM AI」得到模型回答且带 `audit_id` |
| 办理页右栏输入任意句子 | 模型回答，非脚本模板 |
| 点字段「原文 / 来源」 | 预填逻辑 + 来源两层，标注 SOP Agent |
| `systemctl list-timers \| grep certbot` | 续期 timer 存在 |
| 主站 `https://helen-better.top` | 无任何变化 |

## 七、回滚 / 卸载

```bash
cd /opt/sunflow
docker compose -f docker-compose.host.yml down     # 数据卷保留
rm -f /etc/nginx/conf.d/sunflow.conf /etc/nginx/conf.d/sunflow-http.conf
nginx -t && systemctl reload nginx
```

主站配置与证书完全不受影响。若需彻底删除数据卷：`docker volume rm sunflow_sunflow-data`（不可恢复，先按 `DEPLOY.md` 第四节备份）。
