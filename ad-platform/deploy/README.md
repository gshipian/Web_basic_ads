# 广告平台（platform）独立部署手册

本目录与上一级 `ad-platform` 即为完整单站项目。只需上传该站点目录（推荐使用导出的 `ad-platform-deploy.zip`），不必上传其他站点或 `ad-deploy/compose.yaml`。本部署不使用 Caddy。服务为 Nginx、Tomcat、MySQL 三个容器，Certbot 仅按需运行。

## 1. 服务器准备（确认后才执行）

以下命令假设 Linux Ubuntu/Debian、Bash/sh、Docker Engine 和 Docker Compose v2；如不是此环境，请根据实际系统调整，切勿在现有业务服务器上盲目安装、停止软件。安装 Docker 参考 https://docs.docker.com/engine/install/ubuntu/ （其他发行版选择对应指南）。执行 `docker version`、`docker compose version` 检查。在没有现成工具时，Ubuntu/Debian 可安装 `sudo apt update && sudo apt install -y openssl apache2-utils unzip`，分别用于生成随机密钥、生成演示入口密码哈希和解压。下文假设用户已获 Docker 权限；若须 sudo，请为 Docker 命令加 sudo，不要无关修改权限。Docker 权限等同高特权。

在域名服务商的 DNS 控制台添加 A 记录指向此服务器的公网 IPv4；如有 AAAA 记录，应同时确保 IPv6 与相应端口映射可达，否则移除错误记录。开放 TCP 80、443；SSH 仅向可信来源开放。不要对公网开放 3306、8080。若服务位于中国大陆，先确认备案及接入服务要求。运行 `ss -lntp` 检查 80/443 是否被其他服务占用，不擅自停止现有服务。

## 2. 复制并配置

在本机 PowerShell（示例地址按实际替换）：

```powershell
scp ad-platform-deploy.zip user@SERVER_IP:~/
ssh user@SERVER_IP
```

前者仅上传本站 ZIP；后者登录服务器。服务器内执行（解压到不存在的新目录，避免覆盖）：

```sh
unzip ad-platform-deploy.zip
cd ad-platform/deploy
sh prepare.sh demo.example.com
nano .env
```

`prepare.sh` 需要传入真实的域名（上面的 demo.example.com 仅为占位），会生成独立随机 MySQL root/应用密码、站间密钥及 Nginx 外层演示认证文件，并提示为入口账号 `demo` 设置一个强密码。它拒绝覆盖原有配置。`.env` 权限 600；不要上传或提交 `.env`、`runtime/`、`backups/`。若脚本中途失败，检查已有文件后手动处理，不要盲目删除。

每一站：`SITE_DOMAIN` 仅本站主机名；`PUBLIC_URL` 由 Compose 生成；`EXTRA_ALLOWED_ORIGINS` 可追加其他三个 HTTPS Origin（以逗号开头、无空格）；`NGINX_MODE=bootstrap` 用于第一次申请证书。其他域名和内部地址在单站测试中保留 `.invalid` 占位并且不应访问任何真实第三方网站。正式四站联调时填写真实域名，所有服务器使用同一个强随机 `INTERNAL_KEY`，数据库密码则各不相同。

广告平台回查商城：`SHOP_URL=https://商城域名`、`SHOP_INTERNAL=https://商城域名/_internal`；`PEER_SHOP_IP`、`PEER_NEWS_IP`、`PEER_FEED_IP` 分别为三台对端实际出口 IP。`AD_IDENTITY_KEY` 可单独保留原兴趣标识密钥。

## 3. 启动与申请证书

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 db app nginx
```

依次验证 Compose 配置（不打印密钥）、构建本站两个镜像并启动三容器、查看状态、查看启动日志。MySQL 首次由官方入口创建本站库/用户，再执行本站 `init.sql`；已有数据卷的初始化脚本不会重跑。Nginx 启动初期若尝试访问应用可能出现 502，等待 Tomcat 完成 WAR 解包后重试。bootstrap 模式只提供 ACME 文件，请求首页预期 503，不能用这一阶段判定业务故障。

此前确认 DNS 解析已生效且 80 可由公网访问。将下面的域名和邮箱替换为真实值，域名必须等于 `.env` 的 `SITE_DOMAIN`：

```sh
DOMAIN=demo.example.com
EMAIL=your-email@example.com
docker compose run --rm --no-deps certbot certonly --webroot -w /var/www/acme --cert-name "$DOMAIN" -d "$DOMAIN" -m "$EMAIL" --agree-tos --non-interactive
```

Certbot 以一次性容器通过 HTTP-01 验证并保存证书到 `runtime/certs/`，完成后自动移除容器；参考 https://eff-certbot.readthedocs.io/en/stable/using.html#webroot 。如失败检查 DNS、80、AAAA、云服务商防火墙和 Certbot 日志，切勿关闭证书校验。

```sh
nano .env
# 将 NGINX_MODE=bootstrap 改为 NGINX_MODE=https，保存
docker compose up -d --no-deps --force-recreate nginx
docker compose exec nginx nginx -t
docker compose ps
```

这些命令切换 HTTPS 模板、仅重建 Nginx 容器、验证实际生成的 Nginx 配置、查看状态。浏览器访问 `https://你的域名`，先在浏览器弹窗输入外层 `demo` 账号与 prepare 时设置的密码，然后使用原网站账号登录；外层密码不是业务账号，不能授予任何业务角色。本站原始演示密码众所周知，外层认证默认保留，不建议对公众开放演示数据或使用真实个人信息。

从自己的电脑可执行 `curl -I https://你的域名/`（Windows PowerShell 使用 `curl.exe`），预期 401；使用 `curl -u demo https://你的域名/api/session`，根据提示输入入口密码，预期返回本站 JSON 的 site 字段。自动化 HTTPS smoke test（导出包内 `deploy/smoke-test.py`，或项目根目录 `ad-deploy/test-independent-nginx.py`）需要 Python 3，在客户端执行：

```sh
python smoke-test.py --site platform --url https://demo.example.com
```

脚本提示两个密码，不将密码放在命令行；检查有效 HTTPS、匿名权限、静态缓存、CORS、本站登录、Cookie、数据读取、伪造内部路径及退出。默认登录账号：`admin`，原始测试密码 `demo123`，仅用于该隔离演示环境。脚本不提交商品、广告或帖子；业务写入另外手工测试。

## 4. 续期、变更与查看日志

```sh
docker compose run --rm --no-deps certbot renew --dry-run
docker compose run --rm --no-deps certbot renew && docker compose exec -T nginx nginx -s reload
docker compose logs -f --tail=100 nginx app
```

第一条演练续期，第二条检查并续期到期证书、成功后让 Nginx 重新载入证书，第三条持续输出本站日志（Ctrl+C 仅退出日志显示）。生产展示期间可由有 Docker 权限的用户在自己的 crontab 添加每日一次任务，例如 `15 3 * * * cd /实际/绝对路径/ad-platform/deploy && docker compose run --rm --no-deps certbot renew && docker compose exec -T nginx nginx -s reload`；须先验证手工续期和 cron 的 Docker 权限，路径用实际路径。更换域名时修改 `.env`，再回到 bootstrap 申请新域名证书并切回 https；修改站间地址后执行 `docker compose up -d --force-recreate app nginx`（保留数据库）。替换应用镜像时同时重新创建 Nginx，以重新解析容器地址。

## 5. 停止、切换、备份和迁移

以下命令都必须在本站 `deploy/` 目录执行。仅停止且保留容器：`docker compose stop`；恢复：`docker compose start`；移除本站运行容器和本站 Docker 网络、保留数据卷：

```sh
docker compose down
```

随后进入下一站部署目录，不要同时启动两站占用 80/443。各站 Compose project name 不同，数据库卷互不共享。若严格要求服务器上不留前一站业务数据，**先完成备份并确认可恢复、转存到自己电脑**，再由你明确选择对这个已停机的测试项目执行 `docker compose down --volumes`（不可逆删除本站 MySQL 卷），并手动移走该站源码、运行文件和备份；不要使用全局 `docker system prune`。证书是域名级资产，与业务无关；同一域名相继测试时可安全迁移同一有效证书的完整 certs 目录（包含 live/archive/renewal 及符号链接、权限），不要重复申请或公开私钥。

**备份数据库（在 down 前执行）：**

```sh
umask 077
mkdir -p backups
docker compose exec -T db sh -c 'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --no-tablespaces --databases platform' > backups/platform.sql
test -s backups/platform.sql
```

导出本站逻辑库（含表与数据，包括图片 BLOB）；检查命令退出状态、文件非空及可恢复性。备份不包括其他站、账号明文密码、Docker Volume 或会话。目标新服务器创建独立目录、导入同版本镜像，配置 `.env`、域名和密钥，先启动 MySQL：

```sh
docker compose up -d --wait db
docker compose exec -T db sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD"' < backups/platform.sql
```

仅当目标是已确认可覆盖的空白演示库或有可靠备份的迁移专用库时执行恢复；dump 会替换同名表。不要把旧结构未经增量升级直接覆盖当前数据库（旧版应先用项目已有迁移脚本升级）。恢复后执行本站启动、TLS 和业务验收。换服务器若只需要预置演示数据，不用导出数据库，第一次启动会自行初始化。

**可离线迁移镜像：** 首次成功启动后确认 CPU 架构 `uname -m` 和 Docker 镜像架构，目标机应兼容。拉取 Certbot（如未缓存），导出本站四个所需镜像：

```sh
docker pull certbot/certbot:latest
docker save -o platform-images.tar classroom-ad-platform:1 classroom-ad-platform-nginx:1 mysql:8.4 certbot/certbot:latest
```

镜像 tar 只包含本站应用、Nginx 静态资源、MySQL 和 Certbot 镜像，不包含数据库卷、证书私钥或 `.env`。将源码 ZIP 与镜像 tar 单独传输至目标机，配置新的 `.env` 与证书，执行：

```sh
docker load -i platform-images.tar
docker compose up -d --no-build --pull never
```

`--no-build` 不构建，`--pull never` 不拉取镜像；首次使用新域名仍需要公网 ACME 通信或已签发证书。恢复同一广告平台数据时保持原 `AD_IDENTITY_KEY`（如未设置，原有效值为原 INTERNAL_KEY），否则手机号对应的历史匿名化标识可能变化。MySQL 已初始化后修改 `.env` 密码不会自动修改已有 MySQL 用户密码，应使用正确原密码或走正式密码轮换。

## 6. 验收范围

- [ ] 仅本站 Nginx、app、db 运行，Certbot 未常驻；数据库/应用无宿主机端口映射。
- [ ] HTTPS 证书正确，HTTP 自动跳转，入口认证与站内独立登录均有效。
- [ ] 首页、静态资源、Session/Cookie、注册登录、本地目录资源、数据持久化正常。
- [ ] 本站权限拒绝越权；重新创建容器后数据仍存在。
- [ ] 管理员查询、审核和管理已有广告及广告位，查询报表；商城未部署时提交新广告必须拒绝。
- [ ] 未启动其他站点时站间调用不能成功，本站其他功能不应受到影响；记录已有跨站不可用提示。
- [ ] 停止本站后无本站运行容器，另一站可独立启动。

本阶段不能判定跨站广告分发、媒体计费、身份关联或跨站商家审核回调通过。待四台服务器均部署后另行联调。
