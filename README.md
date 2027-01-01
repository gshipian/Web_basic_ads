# Web_basic_ads · 跨网站精准广告投放系统

用户在商城浏览商品后，用绑定相同手机号的账号登录新闻或社区网站，即可看到与近期浏览行为相关的广告。广告平台负责商家资格核验、广告审核、推荐、曝光与点击计费。本项目用于 Web 应用开发课程演示，采用规则评分和模拟计费。

## 系统架构

四个站点各自维护账号、Session 和 MySQL 数据库。站点通过后端 HTTP API 协作，互不直接读写对方的数据库。

```mermaid
flowchart TB
    S["ad-shop 商城"] -->|"商品浏览、商家关联、投放申请"| P["ad-platform 广告平台"]
    P -->|"核验商家资格"| S
    N["ad-news 新闻"] <-->|"请求广告、返回推荐、上报事件"| P
    F["ad-feed 社区"] <-->|"请求广告、返回推荐、上报事件"| P
    S --- SD[("商城库")]
    P --- PD[("广告库")]
    N --- ND[("新闻库")]
    F --- FD[("社区库")]
```

| 目录 | 主要职责 |
| --- | --- |
| [ad-shop](ad-shop/) | 商品浏览、商家入驻与审核、商品管理、行为上报 |
| [ad-platform](ad-platform/) | 广告主与媒体管理、广告审核、兴趣档案、推荐与费用统计 |
| [ad-news](ad-news/) · [ad-feed](ad-feed/) | 各自管理内容，展示广告并上报曝光和点击 |
| [ad-deploy](ad-deploy/) | 部署说明、打包脚本、本地联调与回归测试 |

### 单站请求流程

Nginx 提供静态资源，将 `/api/` 请求反向代理给 Tomcat。请求经 Servlet Filter 处理日志、缓存或特定授权检查，再进入下列四层中的后端部分。

| 层次 | 代码位置 | 职责 |
| --- | --- | --- |
| View | `view/` | HTML、CSS、JavaScript，使用 Fetch 请求 JSON 接口 |
| Controller | `controller/Api.java` | Servlet 路由、请求参数、Session 和响应状态 |
| Service | `service/SiteService.java`、`service/AdService.java` | 账号与业务规则，广告平台执行推荐和计费 |
| DAO | `dao/SiteDao.java`、`dao/Database.java` | 通过 JDBC 操作本站 MySQL，管理事务 |

后端路径相对于每个站点的 `backend/src/main/java/demo/`。

### 一次广告投放如何完成

1. 商城商家通过入驻审核并关联广告主，提交广告申请。平台按审核状态、启用状态、投放时间和剩余预算筛选候选广告。
2. 登录用户查看商品时，商城向平台上报浏览行为。平台用规范化手机号和 HMAC-SHA256 生成广告身份标识，跨站用户名可以不同。
3. 媒体站后端向平台请求广告。平台参考最近 20 条浏览记录，优先匹配最近浏览的同款商品，再考虑类别频次和最近一次匹配的顺序。游客和无历史用户可获得通用广告。
4. 前端用 `IntersectionObserver` 检测广告进入可视区域并上报曝光，用户点击后上报点击并跳转商城。平台按投放 ID 分别去重，使用事务和行锁更新费用。演示费率为曝光 1 分、点击 10 分。

## 独立部署与联调

每站通过 Docker Compose 运行 Nginx、Tomcat 和 MySQL。部署前检查域名解析、监听端口和已有反向代理。公网部署优先使用 HTTPS，单站操作见以下文档。

- [四站独立部署总说明](ad-deploy/四站独立部署_Nginx.md)
- [商城](ad-shop/deploy/README.md) · [广告平台](ad-platform/deploy/README.md) · [新闻](ad-news/deploy/README.md) · [社区](ad-feed/deploy/README.md)

旧 Caddy 联合部署配置与 Windows 本地联调方式继续保留，独立部署时无需上传另外三个站点。

### 跨服务器配置检查

按各站 `.env.example` 和实际 Compose 文件填写，以下为站点部署在域名根路径时的配置要点。

| 站点 | 需要核对的配置 |
| --- | --- |
| 商城 | `PLATFORM_URL`、`PLATFORM_INTERNAL`、`PEER_PLATFORM_IP` |
| 广告平台 | `SHOP_URL`、`SHOP_INTERNAL`、`PEER_SHOP_IP`、`PEER_NEWS_IP`、`PEER_FEED_IP` |
| 新闻与社区 | `SHOP_URL`、`PLATFORM_URL`、`PLATFORM_INTERNAL` |

- **地址**：公开地址用于浏览器跳转，内部地址用于后端通信。例如平台公开地址为 `https://ads.example.com` 时，内部基地址为 `https://ads.example.com/_internal`。联调前替换已接入站点的 `.invalid` 占位值。子路径部署另需核对代理转发、资源路径和 Cookie Path。
- **白名单**：从接收端 Nginx 日志确认发送端的实际出口 IP。商城和平台需要双向核对。保留其他已接入站点的白名单。
- **密钥**：各站使用相同的 `INTERNAL_KEY` 和独立数据库密码。广告平台的 `AD_IDENTITY_KEY` 未显式配置时默认使用 `INTERNAL_KEY`。轮换通信密钥前先固定原身份密钥的有效值，以保持历史兴趣关联。不要提交真实 `.env`、密钥、证书私钥或数据库备份。
- **生效**：先备份配置，沿用原 Compose 项目名和全部覆盖文件。用 `docker compose config -q` 校验后，按需重新创建受影响的服务。仅重启旧容器不会更新环境变量。保留数据库卷。
- **验收**：单站冒烟测试通过后，再用同手机号的两站账号验证商品浏览上报、新闻或社区推荐原因、商品跳转和报表增量。单次有效曝光加一次有效点击应新增 0.11 元模拟费用。另测商家关联与投放审核。

## HTTP 快捷部署候选版

仅限可信网络与模拟数据。HTTP 明文传输口令和会话。每台主机只部署一个站点，已取消 Nginx 外层认证，保留站内登录与接口鉴权。源码 deploy 目录保留 HTTPS 方案，纯 HTTP 请使用以下流程生成的最终 ZIP。

在仓库根目录使用 Python 3.10+、PyYAML 和 POSIX sh 执行。Windows 可使用 WSL。脚本依次生成中间包并校验，勿跳步。

```sh
python3 -X utf8 ad-deploy/export-independent-packages.py
python3 -X utf8 ad-deploy/build-quick-final.py
python3 -X utf8 ad-deploy/quick-http/build-http.py
python3 -X utf8 ad-deploy/quick-http/verify-http.py
python3 -X utf8 ad-deploy/build-http-release.py
python3 -X utf8 ad-deploy/build-uninstall-release.py
python3 -X utf8 ad-deploy/build-no-basic.py
```

交付目录为 `ad-deploy/quick-http-no-basic/`。参阅[单站部署指南](ad-deploy/HTTP-Quick.md)。解压后进入对应站点 deploy 目录运行 `sh deploy.sh`。暂时停站用 `sh stop.sh`。卸载用 `sh uninstall.sh`，默认保留数据库，选择 DELETE 将永久删除本站数据卷。卸载前先备份并移出部署目录。跨站业务需另行联调。
