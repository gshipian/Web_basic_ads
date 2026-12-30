"""Build only the HTTP variant without the outer Nginx password."""
from pathlib import Path
from zipfile import ZipFile
from copy import copy
import re, hashlib

base = Path(__file__).resolve().parent
old = base / 'quick-http-final-uninstall'
out = base / 'quick-http-no-basic'
out.mkdir(exist_ok=True)
hashes = []
for site in ('shop', 'platform', 'news', 'feed'):
    name = f'ad-{site}-quick-http-final.zip'
    root = f'ad-{site}/'
    with ZipFile(old / name) as src:
        assert src.testzip() is None
        data = {n:src.read(n) for n in src.namelist()}
        def edit(path, *pairs):
            key = root + path
            text = data[key].decode()
            for before, after in pairs:
                if before not in text:
                    raise ValueError((key, before))
                text = text.replace(before, after)
            data[key] = text.encode()

        nginx = 'deploy/nginx/http.conf.template'
        conf = data[root+nginx].decode()
        block = conf[conf.index('        # Browser login'):conf.index('        proxy_pass')]
        assert block.count('\n') == 6 and 'limit_except OPTIONS' in block
        edit(nginx, (block, ''), ('        auth_basic "Restricted demo";\n',''),
             ('        auth_basic_user_file /etc/nginx/auth/htpasswd;\n',''))
        edit('deploy/compose.yaml', ('      - ./runtime/auth:/etc/nginx/auth:ro\n',''))
        prepare = data[root+'deploy/prepare.sh'].decode()
        edit('deploy/prepare.sh', (' and htpasswd installed',' installed'),
             (' || [ -e runtime/auth/htpasswd ]',''), (' or htpasswd',''),
             ('command -v htpasswd >/dev/null\n',''),
             (prepare[prepare.index('mkdir -p runtime/auth'):prepare.index('root_password=')],''),
             (' and runtime/auth/htpasswd',''))
        script = data[root+'deploy/deploy.sh'].decode()
        edit('deploy/deploy.sh', ('openssl htpasswd curl','openssl curl'),
             *((line,'') for line in script.splitlines(True) if 'runtime/auth/htpasswd' in line))
        edit('deploy/check.sh', ('= 401 ]','= 200 ]'), ('HTTP 网关未返回预期的 401','HTTP 首页未返回预期的 200'),
             ('HTTP 网关要求认证','HTTP 首页可直接访问'))
        smoke = data[root+'deploy/smoke-test.py'].decode()
        edit('deploy/smoke-test.py',
             *((line,'') for line in smoke.splitlines(True) if line.strip().startswith(
                 ('import base64',"parser.add_argument('--gateway-user'",'gateway_password =','gateway =',
                  'if authorized:',"h['Authorization'] ="))),
             ('authorized=True, ',''), (', authorized=False',''),
             ("call('/', 401, session=False)", "call('/', 200, session=False)"),
             ('public demo is protected by Nginx','homepage opens without gateway credentials'))
        edit('README.md', ('域名、网关密码和证书','域名'))
        edit('deploy/README.md', ('外层认证、',''), ('、htpasswd（apache2-utils）',''),
             ('设置外层 demo 密码。','无需网关密码。演示账号密码公开，请限制访问来源。'),
             ('未认证首页 401','匿名首页 200'), ('依次输入 demo 网关密码和站内','只输入站内'),
             ('数据库及网关密码','数据库密码'), ('401 查外层账号，',''))
        with ZipFile(out/name,'w') as dst:
            for info in src.infolist():
                dst.writestr(copy(info),data[info.filename])
        with ZipFile(out/name) as dst:
            assert dst.testzip() is None and dst.namelist()==src.namelist()
            changed = [n for n in data if src.read(n)!=dst.read(n)]
            assert len(changed)==8
            for n in changed:
                assert not re.search(rb'auth_basic|htpasswd|runtime/auth|gateway_password|authorized=False',dst.read(n))
            compile(dst.read(root+'deploy/smoke-test.py'),'smoke-test.py','exec')
            print(site, len(data), 'CRC/diff OK')
    hashes.append(hashlib.sha256((out/name).read_bytes()).hexdigest()+'  '+name)
(out/'SHA256SUMS.txt').write_text('\n'.join(hashes)+'\n',encoding='ascii',newline='\n')
