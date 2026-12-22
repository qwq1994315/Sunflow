#!/usr/bin/env bash
# SunFlow 接入 helen-better.top 作品集服务器的一键部署脚本（可重复运行）。
#
# 用法（在服务器上）：
#   export SUNFLOW_LLM_API_KEY='sk-xxx'
#   export SUNFLOW_ACCESS_TOKEN='your-portfolio-passphrase'
#   sudo -E bash deploy/setup.sh
#
# 可选环境变量：
#   SUNFLOW_DOMAIN      默认 sunflow.helen-better.top
#   SUNFLOW_REPO_DIR    默认 /opt/sunflow
#   SUNFLOW_EXPECT_IP   默认 49.232.60.103（DNS 预检用，留空跳过）
#
# 脚本不会打印任何密钥，也不会把 .env 写入镜像或仓库。

set -euo pipefail

DOMAIN="${SUNFLOW_DOMAIN:-sunflow.helen-better.top}"
REPO_DIR="${SUNFLOW_REPO_DIR:-/opt/sunflow}"
EXPECT_IP="${SUNFLOW_EXPECT_IP:-49.232.60.103}"
REPO_URL="https://github.com/qwq1994315/Sunflow.git"
BRANCH="sunflow"
CONF_HTTP="/etc/nginx/conf.d/sunflow-http.conf"
CONF_FULL="/etc/nginx/conf.d/sunflow.conf"
CERT_DIR="/etc/letsencrypt/live/${DOMAIN}"

log() { printf '\n\033[1;36m==>\033[0m %s\n' "$*"; }
die() { printf '\n\033[1;31m!! %s\033[0m\n' "$*" >&2; exit 1; }

# ---------- 0. 环境检查 ----------
log "0/8 检查运行环境"
[ "$(id -u)" -eq 0 ] || die "需要 root（写 nginx 配置、签证书）；请用 sudo -E bash deploy/setup.sh"
for cmd in docker nginx certbot curl git python3; do
  command -v "$cmd" >/dev/null 2>&1 || die "缺少命令：$cmd"
done
docker compose version >/dev/null 2>&1 || die "缺少 Docker Compose 插件（docker compose version 失败）"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------- 1. DNS 预检 ----------
log "1/8 DNS 预检 ${DOMAIN}"
RESOLVED="$(python3 -c "import socket,sys; print(socket.gethostbyname(sys.argv[1]))" "$DOMAIN" 2>/dev/null || true)"
[ -n "$RESOLVED" ] || die "域名 ${DOMAIN} 未解析。请先在 DNSPod 添加 A 记录指向 ${EXPECT_IP}，等待生效后重跑。"
echo "    解析到 ${RESOLVED}"
if [ -n "$EXPECT_IP" ] && [ "$RESOLVED" != "$EXPECT_IP" ]; then
  die "解析结果 ${RESOLVED} 与预期 ${EXPECT_IP} 不一致，请检查 DNS 记录。"
fi

# ---------- 2. 拉取代码 ----------
log "2/8 同步代码到 ${REPO_DIR}"
# 国内服务器常连不上 GitHub：若已通过 scp 上传代码包，直接用离线包，不再尝试 clone。
if [ -f "${REPO_DIR}/docker-compose.host.yml" ] && [ -d "${REPO_DIR}/sunflow" ]; then
  echo "    检测到已上传的代码包，使用离线模式（不访问 GitHub）"
else
  if [ -d "${REPO_DIR}/.git" ]; then
    git -C "$REPO_DIR" fetch --quiet origin "$BRANCH"
    git -C "$REPO_DIR" reset --hard --quiet "origin/${BRANCH}"
  else
    git clone --quiet --branch "$BRANCH" "$REPO_URL" "$REPO_DIR"
  fi
fi
cd "$REPO_DIR"

# ---------- 3. 生成 .env ----------
log "3/8 准备 .env"
[ -f .env ] || cp .env.example .env
chmod 600 .env
if ! python3 - <<'PY'
import os, pathlib, sys
p = pathlib.Path('.env')
text = p.read_text(encoding='utf-8')
missing = []
for key, env in [('SUNFLOW_LLM_API_KEY', 'SUNFLOW_LLM_API_KEY'),
                 ('SUNFLOW_ACCESS_TOKEN', 'SUNFLOW_ACCESS_TOKEN')]:
    val = os.environ.get(env, '')
    if val:
        # 覆盖已有值（或追加），避免密钥里出现 sed 特殊字符导致替换出错
        lines = text.splitlines()
        hit = False
        for i, line in enumerate(lines):
            if line.startswith(key + '=') or line.startswith('# ' + key + '='):
                lines[i] = f'{key}={val}'
                hit = True
                break
        if not hit:
            lines.append(f'{key}={val}')
        text = '\n'.join(lines) + '\n'
    else:
        cur = next((l.split('=', 1)[1].strip() for l in text.splitlines()
                    if l.startswith(key + '=')), '')
        if not cur:
            missing.append(env)
p.write_text(text, encoding='utf-8')
if missing:
    print('缺少必填环境变量：' + ', '.join(missing), file=sys.stderr)
    sys.exit(2)
PY
then
  die "请设置 SUNFLOW_LLM_API_KEY 与 SUNFLOW_ACCESS_TOKEN 后重跑（用 sudo -E 传递）。"
fi
echo "    .env 就绪（密钥不会打印）"

# ---------- 4. 临时 80 配置 + 签发证书 ----------
log "4/8 Nginx 80 配置与 TLS 证书"
if [ ! -f "${CERT_DIR}/fullchain.pem" ]; then
  cp deploy/nginx-sunflow.http.conf "$CONF_HTTP"
  rm -f "$CONF_FULL"
  nginx -t >/dev/null 2>&1 || die "nginx -t 失败（临时 80 配置）"
  systemctl reload nginx
  certbot certonly --webroot -w /var/www/html -d "$DOMAIN" \
    --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring \
    || die "certbot 签发失败：确认 DNS 已生效、80 端口可从公网访问"
else
  echo "    证书已存在，跳过签发"
fi
[ -f "${CERT_DIR}/fullchain.pem" ] || die "未找到证书 ${CERT_DIR}/fullchain.pem"

# ---------- 5. 安装完整站点配置 ----------
log "5/8 安装完整 Nginx 站点配置"
rm -f "$CONF_HTTP"
cp deploy/nginx-sunflow.conf "$CONF_FULL"
nginx -t >/dev/null 2>&1 || die "nginx -t 失败（完整配置），请检查 /etc/nginx 与证书路径"
systemctl reload nginx
echo "    nginx 已 reload"

# ---------- 6. 启动应用 ----------
log "6/8 构建并启动 SunFlow 容器"
docker compose -f docker-compose.host.yml up -d --build
docker compose -f docker-compose.host.yml ps

# ---------- 7. 健康检查 ----------
log "7/8 等待应用就绪"
OK=0
for i in $(seq 1 30); do
  if curl -fsS --max-time 3 "http://127.0.0.1:8766/healthz" >/tmp/sunflow-health.json 2>/dev/null; then OK=1; break; fi
  sleep 2
done
[ "$OK" -eq 1 ] || die "应用未就绪，查看日志：docker compose -f docker-compose.host.yml logs -f app"
python3 -m json.tool /tmp/sunflow-health.json

# ---------- 8. 公网验证 ----------
log "8/8 公网链路验证"
for path in /healthz /unlock /home/ism; do
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "https://${DOMAIN}${path}" || true)"
  echo "    https://${DOMAIN}${path} -> ${code}"
done

cat <<EOF

完成。访问 https://${DOMAIN}/ 用口令解锁后即可体验。

常用命令（在 ${REPO_DIR} 下）：
  docker compose -f docker-compose.host.yml logs -f app
  docker compose -f docker-compose.host.yml restart app
  git pull && docker compose -f docker-compose.host.yml up -d --build
  systemctl list-timers | grep certbot      # 确认证书自动续期
EOF
