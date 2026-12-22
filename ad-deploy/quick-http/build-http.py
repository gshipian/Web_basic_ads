"""Generate only the HTTP variants from Quick ZIPs. No server operations."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import difflib, re, hashlib
here=Path(__file__).resolve().parent
def cut(s,a,b):
    return s[:s.index(a)]+s[s.index(b,s.index(a)):]
def edit(name,s,site):
    if name=='compose.yaml':
        s=cut(s,'  certbot:', '\nvolumes:').replace('\n\nvolumes:', '\nvolumes:')
        s=re.sub(r'(?m)^.*(?:HTTPS_BIND|runtime/acme|runtime/certs).*\n','',s)
        return s.replace('${NGINX_MODE:-bootstrap}', 'http').replace('https://','http://')
    if name=='.env.example':
        return re.sub(r'(?m)^(?:# bootstrap:|NGINX_MODE=|HTTPS_BIND=).*\n','',s).replace('https://','http://')
    if name=='nginx/https.conf.template':
        return cut(s,'    location ^~ /.well-known/', '    root /usr/share/nginx/html;').replace('JSESSIONID secure httponly','JSESSIONID httponly')
    if name=='prepare.sh':
        return s.replace('runtime/acme runtime/certs runtime/auth runtime/certbot-work runtime/certbot-logs','runtime/auth').replace('runtime/acme runtime/auth','runtime/auth').replace('challenge files and password hashes','password hashes').replace('outer HTTPS','outer HTTP')
    if name=='deploy.sh':
        s=s.replace('nginx/bootstrap.conf.template nginx/https.conf.template','nginx/http.conf.template')
        s=cut(s,'mode=$(value NGINX_MODE)','running=$(dc ps')
        s=cut(s,'cert="runtime/', 'dc config --quiet')
        return s.replace('( sport = :80 or sport = :443 )','sport = :80').replace('80/443','80').replace(':(80|443)->',':80->').replace('https://','http://')
    if name=='check.sh':
        s=cut(s,'[ "$(value NGINX_MODE)', 'http=$(value HTTP_BIND)').replace('tls=$(value HTTPS_BIND)\n','')
        s=cut(s,'case "$tls"', 'probe()')
        return s[:s.index('[ "$(probe')] + """[ "$(probe --resolve "$domain:80:$http" -w '%{http_code}' "http://$domain/")" = 401 ] || fail "HTTP 网关未返回预期的 401"
echo "PASS HTTP 网关要求认证"
""" + s[s.index('tries=0'):]
    if name=='stop.sh':
        return s.replace('配置与证书','配置')
    if name=='smoke-test.py':
        s=cut(s,"    h, _ = call('/', 301", "    call('/', 401")
        return s.replace('https','http').replace('HTTPS','HTTP').replace("    assert all(flag in cookie.lower() for flag in ('secure', 'httponly', 'samesite=lax')), cookie","    flags = {v.strip().lower() for v in cookie.split(';')[1:]}\n    assert {'httponly', 'samesite=lax'} <= flags and 'secure' not in flags, 'Unexpected Session cookie flags'").replace('secure Session cookie','HTTP Session cookie')
    if name=='README.md':
        return guide(site)
    return s

def guide(site):
    peer={'shop':'PLATFORM_URL、PLATFORM_INTERNAL 和 PEER_PLATFORM_IP。','platform':'SHOP_URL、SHOP_INTERNAL、PEER_SHOP_IP、PEER_NEWS_IP、PEER_FEED_IP。迁移历史记录时保持 AD_IDENTITY_KEY 的原有效值，未设时取原 INTERNAL_KEY。','news':'SHOP_URL、PLATFORM_URL、PLATFORM_INTERNAL。','feed':'SHOP_URL、PLATFORM_URL、PLATFORM_INTERNAL。'}[site]
    account={'shop':'shop-admin','news':'news','platform':'admin','feed':'feed'}[site]
    return f"""# ad-{site} · HTTP 单站部署

仅限受控课程演示网络及模拟数据。HTTP 明文传送外层认证、登录口令、会话和站间凭据，请使用临时独立凭据，在受信任内网中限制来源并避免开放给公网。不要上传 .env、runtime/ 或 backups/。只上传本站 ZIP，其他网站无需运行。

## 环境和启动
Linux（建议 Ubuntu 24.04）、Docker Engine、Compose v2 插件、本机 Docker 权限、sh、unzip、curl、ss、awk、openssl（生成随机值）、htpasswd（apache2-utils）及 GNU 基础工具。需能获取基础镜像及 Maven 依赖。确保 TCP 80 空闲，主机名或 IPv4 在访问端可解析/可达。不要同地址同时运行其他站。使用空目录、干净终端和唯一 Compose 项目 ads-{site}，勿与同名旧安装或旧卷混用。

    unzip ad-{site}-quick-http.zip
    cd ad-{site}/deploy
    sh deploy.sh

输入裸域名或点分 IPv4，不带协议、端口和路径。设置外层 demo 密码。按提示访问 http://主机名或IPv4/，地址必须与 SITE_DOMAIN 一致。避免使用强制加密跳转的域名或旧站 Cookie，必要时换独立测试主机名。仅 Nginx 发布 80，保留外层认证、站内登录及接口权限。脚本使用原有 prepare.sh 创建配置。已有 .env 不重新生成，勿复制旧协议配置。脚本自动构建及启动，重复部署会重建本站网关。

## 验收及运维
在 deploy 目录按需执行：

    sh check.sh
    docker compose ps
    docker compose logs --tail=60 nginx app db
    sh backup.sh
    sh stop.sh
    docker compose start

检查验证容器、数据库计数、Nginx 配置、未认证首页 401 及 Tomcat Session。停止保留数据卷。重新启动后等待服务就绪，再在可信客户端用 Python 3 执行包内脚本，替换示例地址：

    python3 smoke-test.py --site {site} --url http://demo.example.com

依次输入 demo 网关密码和站内 {account} 密码（原演示初始密码 demo123）。完整脚本应通过 8 组检查。另验注册、图片、本站读写和重启持久性。未部署对端时，广告、回调或商品联动可能不可用。本站原始演示账号仅供测试。

## 数据与迁移
数据库 {site} 仅空卷初始化。备份保存到 backups/，转存到安全位置并试恢复。恢复会覆盖同名表，仅在确认可覆盖的空白目标、完成配置后执行，替换文件名：

    docker compose up -d --wait db
    docker compose exec -T db sh -ec 'export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"; exec mysql -uroot --default-character-set=utf8mb4' < backups/实际备份名.sql

导入成功后 sh deploy.sh。容器移除用 docker compose down，保留卷。预构建镜像可另行手动迁移，先在源机执行：

    docker save -o {site}-images.tar classroom-ad-{site}:1 classroom-ad-{site}-nginx:1 mysql:8.4

同架构目标机解压本站并在 deploy 目录准备好配置（新目录可执行 sh prepare.sh 主机名），再执行：

    docker load -i {site}-images.tar
    docker compose up -d --no-build --pull never
    sh check.sh

## 站间与排查
单站保留 .invalid 地址。未来联调设置 {peer}URL 用 http://实际主机，INTERNAL 地址追加 /_internal，PEER 设置真实出口 IP。四站使用同一随机 INTERNAL_KEY，数据库及网关密码各自独立。按需在 EXTRA_ALLOWED_ORIGINS 追加以逗号开头的完整 HTTP Origin。更新后运行 docker compose up -d --force-recreate app nginx。保留原 API 路径和鉴权，联调需单独验收。

端口冲突查 ss -ltn 及 docker ps，不停止其他项目。401 查外层账号，403 查站内权限、Origin 和对端配置，502 查 app 日志与就绪状态。登录不保持时查浏览器 JSESSIONID、主机名和旧 Cookie。旧库凭据不一致时找回原配置，不删除卷。构建失败检查镜像源、Maven 和磁盘。
"""
for site in ('shop','platform','news','feed'):
    root=f'ad-{site}/'
    src=here.parent/'quick-final'/f'ad-{site}-deploy-final.zip'
    out=here/f'ad-{site}-quick-http.zip'
    diff=[]
    with ZipFile(src) as original, ZipFile(out,'w',ZIP_DEFLATED) as z:
        assert original.testzip() is None
        for n in original.namelist():
            b=original.read(n)
            target=n
            if n.startswith(root+'deploy/'):
                name=n[len(root+'deploy/'):]
                if name=='nginx/bootstrap.conf.template':target=None
                if name=='nginx/https.conf.template':target=root+'deploy/nginx/http.conf.template'
                changed=edit(name,b.decode(),site).encode() if target else b''
            else:changed=b
            if b!=changed:
                diff.extend(difflib.unified_diff(b.decode().splitlines(True),changed.decode().splitlines(True),'a/'+n,'b/'+target if target else '/dev/null'))
            if target:
                entry=ZipInfo(target);entry.create_system=3;entry.external_attr=original.getinfo(n).external_attr
                z.writestr(entry,changed,compress_type=ZIP_DEFLATED)
    out.with_suffix('.diff').write_text(''.join(diff),encoding='utf8',newline='\n')
    print(site,out.stat().st_size,hashlib.sha256(out.read_bytes()).hexdigest())
