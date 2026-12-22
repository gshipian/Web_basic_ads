# 四站独立 Docker 部署（Nginx）

**正式部署首选本方案。** 原 `ad-deploy/compose.yaml`、`Caddyfile`、`Dockerfile.gateway` 均原样保留，作为旧版同机四站联调方案；不应上传到单站服务器，也不应使用它们进行正式独立部署。本地 Windows `local-start.ps1`、数据库和原测试脚本不变。

## 1. 新旧方案对比与改动边界

| 项目 | 旧 Caddy 联合部署 | 新 Nginx 独立部署 |
| --- | --- | --- |
| 服务编排 | 四应用共用一个 Compose | 每站自己的 Compose，固定独立项目名 |
| 前端网关 | Caddy 包含四站全部前端 | 每站 Nginx 镜像只包含本站前端 |
| 数据 | 单 MySQL 实例、四库四用户 | 每站单独 MySQL 实例、单业务库和单卷 |
| 站间请求 | Docker 服务名（同一网络） | HTTPS 域名 `/_internal/api/...`，不需要共享网络 |
| TLS | Caddy 自动签发 | Nginx + Certbot webroot 签发与续期 |
| 部署 | 四站一同启动 | 各站可单独安装、启动、停止和搬迁 |
| 业务代码/表结构 | 现有 Servlet/Session/DAO 等 | 原样复用业务逻辑、表结构和种子数据；云端发现 JDBC 加载异常后，仅修复四站数据库连接入口 |

四套配置位于 `ad-shop/deploy/`、`ad-platform/deploy/`、`ad-news/deploy/`、`ad-feed/deploy/`；直接上传某一个 `ad-*` 目录即可。每站新增 `Dockerfile.nginx`、`compose.yaml`、`init.sql`、`.env.example`、`prepare.sh`、两份 Nginx 配置模板和本站 `README.md`；站点根目录新增 `.dockerignore`，已有 `.gitignore` 加入部署私有文件排除规则。每站复用已有 Tomcat Dockerfile。SQL 仅拆分公共初始化文件，平台尾部的 slots 和三条广告仍归平台库；官方 MySQL 入口按环境变量建立库、用户与密码，不使用旧固定数据库密码。

公共 `/api/` 请求转发 Tomcat，保留 Origin、Session、Cookie 等，由 Servlet 响应 CORS/缓存/业务错误；Nginx 不再转发浏览器提交的 X-Key/X-Site/X-Phone/X-Shop-Account/X-Ad-Guest，避免伪造站间身份。Nginx 对静态资源要求重新验证缓存，HTTPS `JSESSIONID` 加 Secure、HttpOnly、SameSite=Lax 且不设置共享域。外层 HTTP Basic 认证保护已知测试密码，只在 HTTPS 内启用；OPTIONS 交还原 Servlet 处理。Tomcat/MySQL 不映射宿主机端口。

广告平台接收商城、新闻、社区发来的已列举内部 API，商城只接收广告平台的身份核验回调。Nginx `/_internal/` 路由限定路径及真实对端 IP，默认拒绝，排除浏览器 Origin，要求密钥请求头存在，不接受客户端 Session Cookie。去掉 `/_internal` 前缀后交由原 Servlet/Filter 校验密钥、身份、方法、业务资源。其他内部路径 404；新闻和社区没有入站内部接口。内网访问仍必须使用 HTTPS 证书正常校验。此配置假设各服务器之间直接连接（或固定 VPN/反代出口）；不能仅凭可伪造的 X-Forwarded-For 判断 IP。若已有 CDN/公网代理/NAT，需要确认实际出站地址和受信任代理配置，不要直接把 ACL 改为 allow all。

## 2. 实际部署前需要确认的服务器信息

| 类别 | 需要的具体信息 |
| --- | --- |
| 云厂商/地域 | 云厂商、服务器地域、大陆/香港/海外、已有备案情况 |
| 系统 | 操作系统名称及版本，例如 Ubuntu 24.04；CPU 架构 x86_64/arm64 |
| 配置 | vCPU、内存、磁盘总量与剩余空间；建议课堂演示单站至少 2 核 4 GB、20 GB 可用，非性能验收指标 |
| 网络 | 公网 IPv4（及 IPv6 是否有）、SSH 端口、80/443 安全组及系统防火墙情况、Docker Hub/GitHub/Maven Central 出站可达性 |
| 域名 | 域名、域名 DNS 服务商、是否可修改 A/AAAA、是否已有其他用途或 HTTPS 证书 |
| 软件 | Docker Engine、Compose 插件版本；现有 Nginx、Apache、宝塔、其他容器或进程是否占用 80/443 |
| 权限 | 是否有 SSH 和 sudo/Docker 权限；不必在聊天中提交 SSH 私钥、密码或域名管理凭据 |

由用户自行在服务器终端运行只读检查：`cat /etc/os-release`、`uname -m`、`nproc`、`free -h`、`df -h`、`ss -lntp`、`docker version`、`docker compose version`（未安装时会提示找不到）。不自动修改/连接服务器。正式切换时另确认四台机器的真实公网出口 IP，并在商城与广告平台中配置相应 ACL。

## 3. 部署包及逐站操作

项目根目录运行：

```powershell
python ad-deploy/export-independent-packages.py
```

生成 `ad-deploy/independent-packages/ad-{shop,platform,news,feed}-deploy.zip`。每包包含本站源代码、部署文件和 HTTPS smoke test，**不含其他站点、现有数据库、运行日志、`.env` 或证书**。ZIP 不是已构建 Docker 镜像；有网络的服务器能构建后，再按本站说明导出镜像 tar。

各站完整的自包含命令说明：

- [商城](../ad-shop/deploy/README.md)
- [广告平台](../ad-platform/deploy/README.md)
- [新闻](../ad-news/deploy/README.md)
- [社区](../ad-feed/deploy/README.md)

第一轮在一台云服务器上逐个部署：商城 → 停止移除 → 广告平台 → 停止移除 → 新闻 → 停止移除 → 社区。反复使用同一真实域名和服务器，暂时将未部署对端 URL 保留为 `.invalid`，避免请求真实第三方。停止时默认 `docker compose down` 保留卷；若展示演练严格要求服务器无前站业务数据，按各站说明备份导出并确认后，再有选择地移除该站测试卷及文件。不要删除其他软件或数据。可复用同一域名的有效证书（完整证书目录安全移交），这样不会重复申请造成签发限制。

## 4. 单站验收清单（尚未在云服务器执行）

| 编号 | 测试 | 预期 | 适用 |
| --- | --- | --- | --- |
| S01 | 当前 Compose 像预期构建且仅有三常驻容器 | 成功 | 四站 |
| S02 | `docker compose ps` 与 `ss -lntp` | MySQL 健康；本站仅映射 80/443 | 四站 |
| S03 | 数据库核查 `SHOW DATABASES` / `SHOW TABLES` | 仅本站业务库（另有系统库），预置数据完整 | 四站 |
| S04 | ACME、有效 HTTPS、HTTP 跳转、外层认证 | 成功，无明文业务认证 | 四站 |
| S05 | 页面、CSS、JS、素材及 Cache-Control | 200，资源布局与原版一致，静态 no-cache、API no-store | 四站 |
| S06 | 注册、登录、退出、Cookie、CORS、旧 Session | 站内原有权限；越权拒绝 | 四站 |
| S07 | 新商家申请、审核、禁用、恢复、商品管理 | 本站原业务行为 | 商城 |
| S08 | 管理员审核已有广告、查询统计和广告位 | 成功 | 广告平台 |
| S09 | 发布/编辑/下架新闻或社区内容 | 成功 | 新闻/社区 |
| S10 | 应用重建后查询数据 | 先前数据仍在（非 down --volumes） | 四站 |
| S11 | 入口伪造 X-* 标头/无密钥访问内部接口 | 拒绝，不获得业务权限 | 四站 |
| S12 | 其他网站未部署时跨站调用 | 不得成功；站内其他业务保持可用 | 四站 |
| S13 | `down` 后启动下一站 | 不共享容器、网络、业务库；新站可占用 80/443 | 四站 |
| S14 | 导出/导入镜像、空白演示库恢复 | 验证可迁移至另一独立环境 | 四站 |

HTTPS test 命令例如 `python ad-deploy/test-independent-nginx.py --site shop --url https://你的域名`，实际执行后记录结果与异常；写操作另行手工测试。新闻/社区向未部署广告平台取广告可能出现原有不可用提示，是否影响内容浏览需实际观察。广告平台无法核验商城商家时必须拒绝创建新广告，不能改成免审核通过。

## 5. 四台服务器正式联调

示例域名 A/B/C/D 是四个不同的实际域名，各自 DNS 指向服务器 A/B/C/D。

| 配置 | 商城 A | 广告平台 B | 新闻 C | 社区 D |
| --- | --- | --- | --- | --- |
| SITE_DOMAIN | shop.example-a.com | ads.example-b.com | news.example-c.com | feed.example-d.com |
| SHOP_URL | Compose 自动本站 | https://shop.example-a.com | 同 B | 同 B |
| PLATFORM_URL | https://ads.example-b.com | Compose 自动本站 | 同 A | 同 A |
| PLATFORM_INTERNAL | https://ads.example-b.com/_internal | 无需 | 同 A | 同 A |
| SHOP_INTERNAL | 无需 | https://shop.example-a.com/_internal | 无需 | 无需 |
| IP ACL | PEER_PLATFORM_IP=B 出口 IP | PEER_SHOP_IP=A、PEER_NEWS_IP=C、PEER_FEED_IP=D | 无需 | 无需 |

每站 `EXTRA_ALLOWED_ORIGINS` 列出另外三个真实 HTTPS origin（以逗号开头、无空格）。全部设置同一个随机 INTERNAL_KEY、分别设置本站数据库密码。AD_IDENTITY_KEY（仅平台）对于迁移已有兴趣档案必须保持原值。站间必须通过有效 HTTPS，不共享 MySQL、Session 或 Docker 网络。运行 `docker compose up -d --force-recreate app nginx` 更新配置，验证 Nginx `nginx -t`。确认服务器实际公网出口 IP 与 ACL 匹配（不得使用浏览器客户端 IP）。

| 编号 | 四台服务器联调项目 | 预期 |
| --- | --- | --- |
| J01 | 四个独立真实域名/各自数据库、入口与 TLS | 通过 |
| J02 | 商家注册审核，关联广告商 | 相同手机号且显式认证关联，不能自动提权 |
| J03 | 商城提交广告、广告商直接提交广告 | 审核通过且启用的关联商城商家才可提交 |
| J04 | 禁用、拒绝、未关联与伪造身份 | 拒绝；旧 Session 无法提交 |
| J05 | 用户浏览商城商品 | 广告平台登记浏览事件，手机号身份一致 |
| J06 | 两个媒体展示个性化/匿名广告 | 登录精准匹配，游客通用广告，互相隔离 |
| J07 | 曝光点击、预算扣减、结算、幂等 | 正确、无重复扣费 |
| J08 | 停止商城或广告平台再以原数据恢复 | 跨站请求失败时不授权，恢复后重测成功 |
| J09 | 错误密钥、错误来源 IP、浏览器 Origin 与伪造 X-* | 被网关或 Servlet 拒绝；合法中继继续成功 |
| J10 | 多用户/多商家与数据归属 | 站间、站内隔离，不能读写其他账户业务 |

所有跨站用例均须在真实四个域名、四台服务器环境中执行，单站 smoke 成功不得视为联调成功。既有本地回归脚本默认 localhost 四端口且部分会修改数据，绝不能直接运行到正式线上数据；使用独立测试数据，并先适配四个 HTTPS URL、独立 Cookie 和网关入口凭据。记录服务器与镜像版本、时间、HTTP 状态、相关证据、失败原因及复测结果，不写入真实密钥。

## 6. 本机交付核查

在项目根目录执行 `python ad-deploy/check-independent-config.py`。已完成 24 项静态检查（四站每站六项：SQL 与原始本站语句一致、容器及端口、Nginx 配置保护、内部路由、密钥及忽略规则、ZIP CRC 和隔离清单）；Python 脚本编译检查通过。当前 Windows 环境无 Docker CLI，Git Bash 受沙箱限制无法运行，因此尚未执行 Compose 实际解析、Nginx `nginx -t`、Shell 运行、MySQL 初始化、真实容器、证书/真实 HTTP 或跨站联调。以上全部需要待服务器环境确认后完成，不将静态检查视为运行验收。

参考文档： [Nginx 官方镜像模板](https://hub.docker.com/_/nginx)、[Nginx reverse proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)、[MySQL 官方镜像初始化](https://hub.docker.com/_/mysql)、[Certbot webroot](https://eff-certbot.readthedocs.io/en/stable/using.html#webroot)。

### 云端首站部署补正（2026-12-22）

商城首次真实部署已证实三容器启动、MySQL 初始化（content 3 条、users 与 merchant_applications 表存在）、真实域名 HTTPS 和 `/api/session` HTTP 200；`/api/products` HTTP 500。Tomcat 的 localhost 日志明确为 `java.sql.SQLException: No suitable driver found`。已在四站 `demo/dao/Database.java` 的 `open()` 中显式加载 `com.mysql.cj.jdbc.Driver`，驱动缺失时抛出明确 SQLException；不修改 JDBC URL、数据库权限、表结构及业务逻辑。四个 ZIP 已重新导出，静态检查新增每站 JDBC 加载检查（28/28 通过）。用本地 JDK 21 按 Java 17 目标编译，并用本机 Connector/J 9.7.0 模拟父类加载器先初始化 DriverManager、子类加载器再加载 JDBC，四站均成功注册驱动；该测试未连接生产数据库，也不是云端 Connector/J 8.4.0 的真实验收。云端仅重建 app 容器并重新创建 Nginx（解析新容器地址），不要删除 MySQL 数据卷；修复后的真实接口结果仍待复测。


2026-12-22：云端商城截图已显示 3 件商品及正确价格，说明 JDBC 修复后商品读取恢复。动态中文乱码、图片占位，疑似 MySQL 初始化客户端把 UTF-8 SQL 按 latin1 解释。四站独立 init.sql 均显式声明 SET NAMES utf8mb4；原始 SQL、表结构和业务逻辑不变。已生成 repair-shop-demo-encoding.sql，仅修复与已知乱码精确匹配的 3 条初始商品字段，先备份再执行，不重建数据库。四个部署 ZIP 已重新导出，静态检查 28/28；当前环境没有 Docker，尚未实测该 SQL 在云端的修复结果，等待服务器验证。
