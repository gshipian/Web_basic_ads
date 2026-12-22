#!/bin/sh
set -eu
. "$(dirname "$0")/common.sh"
need mktemp date
configured
umask 077
mkdir -p backups
tmp=$(mktemp "backups/$site-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
trap 'rm -f "$tmp"' EXIT
dc exec -T db sh -ec 'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysqldump -uroot --single-transaction --hex-blob --no-tablespaces --set-gtid-purged=OFF --databases "$MYSQL_DATABASE"' > "$tmp" || fail "导出失败"
grep -q 'CREATE TABLE .*users' "$tmp" || fail "备份缺少 users"
grep -q 'CREATE TABLE .*content' "$tmp" || fail "备份缺少 content"
ln "$tmp" "$tmp.sql" || fail "备份保存失败"
echo "备份成功 $tmp.sql，请安全转存并在空库验证"
