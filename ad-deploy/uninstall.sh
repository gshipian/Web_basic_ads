#!/bin/sh
set -eu
. "$(dirname "$0")/common.sh"
configured
[ -t 0 ] || fail "请在交互终端执行"
project="ads-$site"
volume="${project}_db-data"
case "$(docker context inspect --format '{{.Endpoints.docker.Host}}')" in
    unix://*) ;;
    *) fail "仅支持本机 Docker" ;;
esac
case "${DOCKER_HOST:-unix:///var/run/docker.sock}" in unix://*) ;; *) fail "拒绝远程 Docker" ;; esac
echo "当前项目 $project  域名 $domain  目录 $(pwd -P)"
dc ps -a
echo "将移除本站容器、默认网络及两个本站镜像标签。保留目录、配置、备份、证书和基础镜像。"
printf '第一次确认，请输入项目名 %s，其他输入取消 > ' "$project"
read -r answer || exit 1
[ "$answer" = "$project" ] || { echo "已取消"; exit 0; }
printf '数据库默认保留。永久删除 %s 请填 DELETE，保留按回车 > ' "$volume"
read -r mode || exit 1
case "$mode" in
    '') confirm="KEEP $project" ;;
    DELETE)
        owner=$(docker volume inspect --format '{{index .Labels "com.docker.compose.project"}}/{{index .Labels "com.docker.compose.volume"}}' "$volume")
        [ "$owner" = "$project/db-data" ] || fail "数据卷归属不符"
        echo "警告：将永久删除本站数据库，无法撤销。需要备份请先取消并运行 sh backup.sh。"
        confirm="DELETE $project" ;;
    *) echo "已取消"; exit 0 ;;
esac
printf '第二次确认，请完整输入 %s，其他输入取消 > ' "$confirm"
IFS= read -r answer || exit 1
[ "$answer" = "$confirm" ] || { echo "已取消"; exit 0; }
dc down
if [ "$mode" = DELETE ]; then
    docker volume rm "$volume"
else
    echo "未删除数据库卷 $volume，请保留 .env"
fi
for tag in "classroom-ad-$site:1" "classroom-ad-$site-nginx:1"; do
    if docker image inspect "$tag" >/dev/null 2>&1; then
        docker image rm "$tag" || fail "容器已移除，镜像清理未完成，请检查 $tag"
    fi
done
echo "$project 卸载完成，部署文件仍保留。"
