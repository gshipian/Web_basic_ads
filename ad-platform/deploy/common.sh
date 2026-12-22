#!/bin/sh
set -eu
cd "$(dirname "$0")"
site=platform
fail() { echo "失败：$*" >&2; exit 1; }
need() { for tool in "$@"; do command -v "$tool" >/dev/null || fail "缺少 $tool"; done; }
need docker grep sed
grep -qx "name: ads-$site" compose.yaml || fail "站点与 compose.yaml 不一致"
docker compose version >/dev/null || fail "需要 Docker Compose v2"
docker info >/dev/null || fail "请检查 Docker 服务和用户权限"
dc() { docker compose --project-name "ads-$site" --env-file .env -f compose.yaml "$@"; }
value() { sed -n "s/^$1=//p" .env; }
configured() {
    [ -s .env ] || fail "缺少 .env，请先部署"
    domain=$(value SITE_DOMAIN)
    printf '%s\n' "$domain" | grep -Eq '^([a-z0-9][a-z0-9-]*\.)+[a-z0-9][a-z0-9-]*$' || fail "域名格式错误"
    [ "$domain" != demo.example.com ] || fail "请替换模板域名"
    for key in DB_PASSWORD MYSQL_ROOT_PASSWORD INTERNAL_KEY; do
        [ -n "$(value "$key")" ] || fail ".env 缺少 $key"
    done
    dc config --quiet || fail "Compose 配置无效"
}
