# Web_basic_ads

正式部署推荐使用各站独立的 Nginx + Tomcat + MySQL Compose 配置：

- [四站独立部署总说明](ad-deploy/四站独立部署_Nginx.md)
- [商城](ad-shop/deploy/README.md) · [广告平台](ad-platform/deploy/README.md) · [新闻](ad-news/deploy/README.md) · [社区](ad-feed/deploy/README.md)

旧 Caddy 联合部署配置与 Windows 本地联调方式继续保留，独立部署时无需上传另外三个站点。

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
