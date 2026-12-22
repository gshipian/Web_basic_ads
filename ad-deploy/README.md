# 多站点广告投放系统

## 推荐部署方式：四站独立 Nginx

正式部署请使用每站 `deploy/` 目录的 Nginx + Tomcat + MySQL Docker Compose，上传单个网站即可。完整说明和测试清单见 [四站独立部署（Nginx）](四站独立部署_Nginx.md)。旧 Caddy 联合部署文件仅保留供历史同机联调，以下原方案不用于单站独立部署。

## 原方案与项目说明（旧版 Caddy 联合部署）

四站统一采用 `view → controller → service → dao` 分层。前端资源在各站的 `view/`，后端三个 Java 包在 `backend/src/main/java/demo/`，各站的 README 列出了具体职责。

四个网站分别为：拾光好物（商城）、星投广告（广告平台）、知澜新闻（新闻）、拾野社区（图文社区）。各站具有独立名称、页面布局和本地图片资源。前端改版及多人并发测试见 [前端改版与并发测试.md](前端改版与并发测试.md)。

四个独立网站，HTML/JS 前端与 Servlet JSON 后端分离。MySQL 四库四账号，各站无跨库访问。

1. 安装 Docker Compose。复制 `.env.example` 为 `.env`，填写四个域名和随机 INTERNAL_KEY。
2. 将域名解析到服务器，开放 80/443。Caddy 自动申请 HTTPS 证书（需要公网可达）。
3. 在本目录运行 `docker compose up -d --build`。首次初始化数据库。
4. 每站独立注册和登录。预置账号与手机号匹配演示见[独立账户与手机号匹配](独立账户与手机号匹配.md)。
5. 登录平台 merchant 创建广告（预算单位分），admin 审核通过。在商城和媒体分别登录绑定同一手机号的本站账号，再从商品详情触发广告推荐。

换服务器：保留四站目录及本目录，可重新构建；也可先 docker save 导出四个应用镜像及 gateway 镜像，目标机 docker load 后执行 docker compose up -d --no-build。数据库镜像也需能拉取或提前导入。前端文件已打包进 gateway 镜像。必须携带 compose.yaml、.env 和 init.sql。
已有旧版数据库时，先按[升级说明](独立账户与手机号匹配.md#升级已有数据库)升级账户表，并以 MySQL 管理账号导入 `migrate-shop-catalog.sql`，再构建并启动新版。本机启动脚本会自动升级旧库。商品价格以分存储，上传的商品图保存在商城库。


投放费用均以分存储；媒体统计中的 cents 为收益分。预置三条已通过审核的广告。管理员也可审核商家新建广告。

## HTTP API

接口以 `/api` 开头。带请求体的写操作接收 `application/json`。成功创建返回 `201`，可单独读取的资源会附带 `Location`。成功修改或删除返回 `204`，资源不存在返回 `404`，方法不支持返回 `405` 和 `Allow`。浏览器跨站请求可以通过 `OPTIONS` 预检。

| 资源 | 方法和路径 |
| --- | --- |
| 账号和会话 | `POST /accounts`；`GET /session`、`POST /session`、`DELETE /session` |
| 商品、新闻、社区帖子 | 分别用 `/products`、`/articles`、`/posts`。集合支持 `GET` 和 `POST`，单条资源支持 `GET`、`PATCH` 和 `DELETE`。商城图片用 `GET /products/{id}/image` |
| 广告 | `GET /ads`、`POST /ads`、`GET /ads/{id}`、`PATCH /ads/{id}`；`PUT /ads/{id}/approval` 提交审核结果，`PUT /ads/{id}/status` 设置投放状态 |
| 商品浏览与广告分发 | `POST /browsing-events`、`POST /ad-deliveries`、`GET /ad-deliveries/{id}`。没有可投广告时，创建分发返回 `204` |
| 曝光与点击 | `PUT /ad-deliveries/{id}/impression`、`PUT /ad-deliveries/{id}/click` |
| 广告位 | `GET /slots`、`PUT /slots/{site}` |
| 会员、兴趣与报表 | `GET /members`、`POST /members`、`PATCH /members?username=…`、`GET /profiles`、`DELETE /profiles?who=…`、`GET /stats` |

商城和媒体后端按相同的资源路径转发已登录用户的请求，转发身份来自本站会话。媒体游客可以浏览通用广告，曝光与点击仅能针对当前匿名会话的投放记录；匿名身份由本站服务端生成且按媒体隔离，不读取个人兴趣档案、不接受客户端指定手机号，也不能查询投放回执。广告平台的浏览事件、分发和计费接口只接受授权站点的后端请求。部署时一起更新四站前后端及网关。

旧版联调结果见本机测试记录。真实跨主域名 HTTPS 的部署验证需在服务器环境执行。

## 登录与数据权限

| 站点 | 未登录可用入口 | 登录后的业务权限 |
| --- | --- | --- |
| 商城 | 登录、注册、会话状态和已上架商品及图片 | 普通账号浏览和使用本站推荐功能。商家管理自己的商品并提交推广。 |
| 新闻、社区 | 登录、注册、会话状态、已发布内容及通用广告（仅本站匿名会话分发、曝光与点击） | 登录后可查看精准推荐。指定媒体账号管理本站内容，包括已下架的内容。 |
| 广告平台 | 登录、注册和会话状态 | 商家访问自己的广告和报表，媒体访问自己的广告位和报表。管理员审核广告、管理会员和兴趣档案。 |

默认目录和详情接口只返回已发布内容。管理视图用 `?manage=1`，由后端校验角色与资源归属。商城旧版程序的商品管理账号为 `merchant`，升级 SQL 会将已有商品归到该账号。新商品的归属来自创建人的本站会话。商城商家向平台提交推广时，平台根据 `shop_advertisers` 里的授权关联决定广告归属。


## 请求与操作日志

四站各自在自己的应用中注册 `RequestLoggingFilter`。请求和操作日志由本站 Tomcat 写入本站运行日志。

- `HTTP site=` 记录到达 Tomcat 的请求方法、路径、响应状态和耗时。后台写操作的实际结果可查对应 HTTP 状态。
- `UI site=` 记录登录后的页面操作。浏览器通过本站的 `POST /api/ui-events` 上报，Filter 校验登录状态、来源和事件字段后写日志。操作记录只含固定类型、目标和必要的数字资源编号。
- 本机可在启动脚本使用的运行目录中查看 `<站点>/logs/error.log`。站点目录为 `shop`、`platform`、`news`、`feed`。
- Docker 部署时，在 `ad-deploy` 下运行 `docker compose logs -f shop platform news feed`。静态文件由 Caddy 提供，页面操作仍通过本站的 Filter 记录。

## 商城商家入驻与账户管理

详见[商城商家入驻与账户管理](商城商家入驻与账户管理.md)。旧库增加 `migrate-shop-members.sql` 增量迁移；本机启动脚本自动执行。
