# platform

| 分层 | 目录 | 职责 |
|---|---|---|
| view | view/ | HTML、CSS、JavaScript 和静态素材 |
| controller | backend/src/main/java/demo/controller/ | Servlet 接口、请求参数和会话 |
| service | backend/src/main/java/demo/service/ | 登录与授权码、广告投放和计费规则 |
| dao | backend/src/main/java/demo/dao/ | JDBC 连接、数据库查询、写入和事务 |

调用顺序：view → controller → service → dao。

参见[部署说明](../ad-deploy/README.md)。
