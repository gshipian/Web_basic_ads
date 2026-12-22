#!/bin/sh
set -eu
. "$(dirname "$0")/common.sh"
need curl sleep
configured
dc ps
for svc in db app nginx; do
    id=$(dc ps --status running -q "$svc")
    [ -n "$id" ] || fail "$svc 未运行"
done
[ "$(docker inspect --format '{{.State.Health.Status}}' "$(dc ps -q db)")" = healthy ] || fail "MySQL 尚未健康"
dc exec -T db sh -ec 'export MYSQL_PWD="$MYSQL_PASSWORD"; exec mysql --protocol=TCP -h127.0.0.1 -u"$MYSQL_USER" "$MYSQL_DATABASE" -e "SELECT COUNT(*) FROM users; SELECT COUNT(*) FROM content;"' || fail "应用数据库账号查询失败"
echo "PASS MySQL"
dc exec -T nginx nginx -t || fail "Nginx 配置错误"
[ "$(value NGINX_MODE)" = https ] || fail "仍处于证书初始化模式"
http=$(value HTTP_BIND)
tls=$(value HTTPS_BIND)
case "$http" in ''|0.0.0.0) http=127.0.0.1;; esac
case "$tls" in ''|0.0.0.0) tls=127.0.0.1;; esac
probe() { curl -q --noproxy '*' -sS --max-time 8 -o /dev/null "$@"; }
[ "$(probe --resolve "$domain:80:$http" -w '%{http_code} %{redirect_url}' "http://$domain/")" = "301 https://$domain/" ] || fail "HTTP 跳转异常"
[ "$(probe --resolve "$domain:443:$tls" -w '%{http_code}' "https://$domain/")" = 401 ] || fail "HTTPS 证书或网关保护异常"
echo "PASS HTTP/HTTPS 与网关认证要求"
tries=0
until dc exec -T app bash -ec 'exec 3<>/dev/tcp/127.0.0.1/8080; printf "GET /api/session HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n" >&3; cat <&3' 2>/dev/null | grep -Eq '"site"[[:space:]]*:[[:space:]]*"platform"'; do
    tries=$((tries+1))
    [ "$tries" -lt 30 ] || fail "Tomcat 未返回本站 Session，请检查 docker compose logs --tail=60 app"
    sleep 2
done
echo "PASS Tomcat /api/session ($site)，公网登录另跑 smoke-test.py"
