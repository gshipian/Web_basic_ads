#!/bin/sh
set -eu
. "$(dirname "$0")/common.sh"
need openssl htpasswd curl ss awk
for f in ../Dockerfile ../.dockerignore ../backend/pom.xml ../view/index.html ../view/app.js ../view/style.css ../view/assets/creative.webp ../view/assets/digital.svg Dockerfile.nginx .env.example prepare.sh check.sh backup.sh stop.sh init.sql nginx/bootstrap.conf.template nginx/https.conf.template; do
    [ -s "$f" ] || fail "缺少 $f"
done
[ -d ../backend/src/main/java ] || fail "缺少 Java 源码"
grep -qx "USE $site;" init.sql || fail "初始化库不匹配"
if [ ! -e .env ]; then
    [ ! -e runtime/auth/htpasswd ] || fail "已有认证文件，请先找回原 .env"
    volumes=$(docker volume ls -q --filter "label=com.docker.compose.project=ads-$site")
    [ -z "$volumes" ] || fail "已存在本站卷，请先找回原 .env，不能重新生成密码"
    printf '输入已解析到本机的域名（不带协议和路径）：'
    read -r host
    sh prepare.sh "$host"
fi
configured
grep -q '^demo:.' runtime/auth/htpasswd || fail "缺少 demo 网关认证"
mode=$(value NGINX_MODE)
case "$mode" in bootstrap|https) ;; *) fail "NGINX_MODE 必须为 bootstrap 或 https";; esac
running=$(dc ps --status running -q nginx)
if [ -z "$running" ]; then
    listeners=$(ss -H -ltn '( sport = :80 or sport = :443 )')
    [ -z "$listeners" ] || fail "80/443 已被占用，未停止任何服务"
    ports=$(docker ps --format '{{.Ports}}')
    if printf '%s\n' "$ports" | grep -Eq ':(80|443)->'; then fail "其他容器已发布 80/443"; fi
fi
cert="runtime/certs/live/$domain"
valid_cert() {
    [ -s "$cert/fullchain.pem" ] && [ -s "$cert/privkey.pem" ] &&
    openssl x509 -in "$cert/fullchain.pem" -noout -checkend 0 >/dev/null &&
    openssl x509 -in "$cert/fullchain.pem" -noout -checkhost "$domain" | grep -q 'does match' &&
    openssl x509 -in "$cert/fullchain.pem" -pubkey -noout > /dev/null &&
    [ "$(openssl x509 -in "$cert/fullchain.pem" -pubkey -noout)" = "$(openssl pkey -in "$cert/privkey.pem" -passin pass: -pubout)" ]
}
if ! valid_cert; then
    [ "$mode" = bootstrap ] || fail "HTTPS 证书异常，请恢复证书或按手册续期，未降级"
    [ ! -d "$cert" ] || fail "已有不完整或失效的证书，请核查"
    echo "缺少证书。请确认 DNS、80/443、Let's Encrypt 服务条款。仅启动 ACME 验证入口，首页暂为 503。"
    printf '同意条款并申请证书请输入联系邮箱，回车取消：'
    read -r email
    [ -n "$email" ] || fail "已取消申请"
    dc up -d --build --no-deps nginx
    dc exec -T nginx nginx -t
    dc run --rm --no-deps certbot certonly --webroot -w /var/www/acme --cert-name "$domain" -d "$domain" -m "$email" --agree-tos --non-interactive || fail "签发失败，检查 DNS 和 80 端口后重试"
    valid_cert || fail "证书或私钥验证失败"
fi
if [ "$mode" = bootstrap ]; then
    sed -i 's/^NGINX_MODE=bootstrap$/NGINX_MODE=https/' .env
fi
dc config --quiet
dc up -d --build db app
dc up -d --build --no-deps --force-recreate nginx
sh check.sh
echo "访问 https://$domain/  检查 sh check.sh  备份 sh backup.sh  停止 sh stop.sh"
