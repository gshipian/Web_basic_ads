# 多站点广告投放系统

四站统一采用 `view → controller → service → dao` 分层。前端资源在各站的 `view/`，后端三个 Java 包在 `backend/src/main/java/demo/`，各站的 README 列出了具体职责。

四个网站分别为：拾光好物（商城）、星投广告（广告平台）、知澜新闻（新闻）、拾野社区（图文社区）。各站具有独立名称、页面布局和本地图片资源。前端改版及多人并发测试见 [前端改版与并发测试.md](前端改版与并发测试.md)。

四个独立网站，HTML/JS 前端与 Servlet JSON 后端分离。MySQL 四库四账号，各站无跨库访问。

1. 安装 Docker Compose。复制 `.env.example` 为 `.env`，填写四个域名和随机 INTERNAL_KEY。
2. 将域名解析到服务器，开放 80/443。Caddy 自动申请 HTTPS 证书（需要公网可达）。
3. 在本目录运行 `docker compose up -d --build`。首次初始化数据库。
4. 账号 admin / merchant / news / feed / user1 / user2，演示密码均为 demo123。
5. 登录平台 merchant 创建广告（预算单位分），admin 审核通过。普通访客在商城点击商品，再打开媒体网站刷新推荐。
6. 匿名演示需允许第三方 Cookie；统一账户登录使用跳转和一次性码，媒体也需完成登录。

换服务器：保留四站目录及本目录，可重新构建；也可先 docker save 导出四个应用镜像及 gateway 镜像，目标机 docker load 后执行 docker compose up -d --no-build。数据库镜像也需能拉取或提前导入。前端文件已打包进 gateway 镜像。必须携带 compose.yaml、.env 和 init.sql。
不迁移旧数据。普通重启保留当前数据库。需要清空演示数据时，在确认无须保留后执行 docker compose down -v，再启动。


投放费用均以分存储；媒体统计中的 cents 为收益分。预置三条已通过审核的广告。管理员也可审核商家新建广告。
本机已完成真实 Tomcat/MySQL 联调：14 项自动接口测试及四账号数据库隔离检查通过，并验证了 Chrome 商品浏览、媒体广告、点击跳转和统一登录。详细范围见“本机测试结果.md”。Docker 和真实跨主域名 HTTPS 验收尚未执行。
