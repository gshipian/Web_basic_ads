# 四站 HTTP 课程演示交付说明

只发给每台主机对应的一个 ZIP。与同一站旧版本共用 Compose 项目名，不要在同一 Docker 主机并行运行同站新旧版本。当前线上新闻站无需为整理文件而重装。SHA256SUMS.txt 用于校验传输，Linux 在下载目录运行 sha256sum --ignore-missing -c SHA256SUMS.txt。

|站点|包文件|解压目录|测试代号|站内验收账号|
|---|---|---|---|---|
|商城|ad-shop-quick-http-final.zip|ad-shop/deploy|shop|shop-admin|
|广告|ad-platform-quick-http-final.zip|ad-platform/deploy|platform|admin|
|新闻|ad-news-quick-http-final.zip|ad-news/deploy|news|news|
|社区|ad-feed-quick-http-final.zip|ad-feed/deploy|feed|feed|

## 单站操作
使用受控内网及模拟数据，防火墙限定来源，HTTP 不加密口令、会话或站间凭据。不要直接开放给公网。要求 Linux、Docker Engine（BuildKit）、Compose v2、unzip、openssl、apache2-utils、curl、ss、awk、GNU 基本工具，80 空闲、镜像和 Maven 仓库可达。每台仅执行对应行，在无同名旧项目和旧卷的空闲目录开始：

    unzip ad-shop-quick-http-final.zip && cd ad-shop/deploy && sh deploy.sh
    unzip ad-platform-quick-http-final.zip && cd ad-platform/deploy && sh deploy.sh
    unzip ad-news-quick-http-final.zip && cd ad-news/deploy && sh deploy.sh
    unzip ad-feed-quick-http-final.zip && cd ad-feed/deploy && sh deploy.sh

输入裸域名或可达 IPv4，设置独立的外层 demo 密码。浏览器访问 http://所填主机/。部署检查 sh check.sh，备份 sh backup.sh，停止 sh stop.sh，恢复 docker compose start。各包 deploy/README.md 含恢复与迁移步骤。不要转发实际 .env 和 runtime 目录。

在 deploy 目录或复制该目录的 smoke-test.py 到客户端，替换站点代号和地址：

    python3 smoke-test.py --site news --url http://demo.example.com

输入网关密码和本站对应演示密码，预期 8/8。再用浏览器注册、登录、刷新并验证角色权限和本站写入。若 POST 登录成功后刷新变游客，先开无痕窗口，再清除本站旧 JSESSIONID。首次 401 表示网关拦截，带凭据仍 401 则检查外层密码。媒体站对端离线时广告区域报错与本站会话分开排查。

## 后续四机配置
单站保留 .invalid。联调前分别备份配置，统一 INTERNAL_KEY，保持数据库密码独立。广告平台迁移已有数据时保持原 AD_IDENTITY_KEY 有效值。商城填 PLATFORM_URL、PLATFORM_INTERNAL、PEER_PLATFORM_IP；广告平台填 SHOP_URL、SHOP_INTERNAL 和 PEER_SHOP_IP、PEER_NEWS_IP、PEER_FEED_IP；媒体填 SHOP_URL、PLATFORM_URL、PLATFORM_INTERNAL。URL 使用 http://实际主机，内部 URL 末尾追加 /_internal，PEER 填真实出口 IP。按实际浏览器请求来源设置 EXTRA_ALLOWED_ORIGINS。更新后在各自 deploy 目录执行 docker compose up -d --force-recreate app nginx。检查商家关联与审核、商品浏览上报、广告审核、两媒体展示、曝光点击及结算。外层认证对跨域商品读取的影响需实测，勿关闭鉴权。

## 版本与证据
本版在原 quick-http 基础上，Dockerfile 改用站点隔离的 BuildKit 依赖缓存、单线程下载、详细日志；新增根 settings.xml 限定 central 镜像，首次失败后 5 秒重试一次，再失败尝试基础镜像默认仓库。deploy/deploy.sh 增加配置文件预检，deploy/README.md 更新文件名与排障。源码、SQL、Nginx、Compose 及测试脚本逐字节保持。原包在相邻 quick-http 目录，可用于回滚构建配置，不要覆盖线上目录或删除数据库卷。
- 用户实测：新闻 HTTP 版在云端手动调整 Maven 镜像与并发后完成启动和 8/8，处理浏览器旧 Cookie 后用户确认测试通过。其余三站早期使用过加密版，不能计为 HTTP 新包实测。
- 本版静态 PASS：四个 ZIP 解压和 CRC、差异白名单、XML、24 个 Shell 文件及通用构建命令语法树、4 份 YAML、Python 测试语法、文件名敏感项检查。
- NOT TESTED：本批 ZIP 真实 Docker 构建、缓存复用、断网重试与回退、HTTP 回归、数据恢复、四机业务联调。详细见各包内手册。四个 ZIP 都是源码包，无法保证断网首次构建成功。
