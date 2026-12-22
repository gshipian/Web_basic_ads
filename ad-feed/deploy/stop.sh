#!/bin/sh
set -eu
. "$(dirname "$0")/common.sh"
configured
dc stop
dc ps -a
echo "已停止 $site，保留容器、卷、配置与证书"
