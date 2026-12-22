from pathlib import Path
import re,zipfile,tempfile,hashlib,shlex,sys
base=Path(__file__).resolve().parent
dest=base/'quick-final'
dest.mkdir(exist_ok=True)
sites=['shop','platform','news','feed']
extra=['common','backup','check','stop','deploy']
for site in sites:
 root=f'ad-{site}/'
 out=dest/f'ad-{site}-deploy-final.zip'
 with zipfile.ZipFile(base/'independent-packages'/f'ad-{site}-deploy.zip') as old:
  names=old.namelist()
  data={}
  for n in names:
   assert n.startswith(root) and '..' not in n and '\\' not in n
   p=base/'test-independent-nginx.py' if n.endswith('/smoke-test.py') else base.parent/n
   assert p.read_bytes()==old.read(n),n
   data[n]=old.read(n)
  readme=root+'README.md'
  data[readme]=data[readme].replace(b'../ad-deploy/README.md',b'deploy/README.md')+'\n快捷部署：进入 deploy 目录执行 `sh deploy.sh`，按提示设置域名、网关密码和证书。检查 `sh check.sh`，备份 `sh backup.sh`，停止 `sh stop.sh`。下方链接所指的 deploy/README.md 保留原手动流程，可按需查阅。\n'.replace("下方","上方").encode()
  for k in extra:
   n=root+'deploy/'+k+'.sh'
   data[n]=(base.parent/n).read_bytes()
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
   for n,b in data.items():
    i=zipfile.ZipInfo(n);i.create_system=3;i.external_attr=(0o100755 if n.endswith('.sh') else 0o100644)<<16
    z.writestr(i,b,compress_type=zipfile.ZIP_DEFLATED)
 print('built',out.name,len(data))
for site in sites:
 root=f'ad-{site}/'
 out=dest/f'ad-{site}-deploy-final.zip'
 with zipfile.ZipFile(out) as z, tempfile.TemporaryDirectory() as tmp:
  assert z.testzip() is None
  z.extractall(tmp)
  for n in z.namelist():
   p=Path(tmp)/n
   assert p.read_bytes()==z.read(n)
   assert n.startswith(root) and not re.search(r'/(?:\.env$|runtime/|backups?/|target/|\.git/|__pycache__/)|\.(?:pem|key|p12|log|tmp|tar|gz|zip|bak|pyc)$',n,re.I)
   assert not n.endswith('.sql') or n==root+'deploy/init.sql'
   if n.endswith('.webp'):continue
   s=p.read_text(encoding='utf8')
   assert not re.search(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|xiaogushipian\.site|122\.51\.233\.222|AKIA[A-Z0-9]{16}|ghp_[a-zA-Z0-9]{30,}|(?m:^(?:INTERNAL_KEY|AD_IDENTITY_KEY|MYSQL_ROOT_PASSWORD|DB_PASSWORD)=[a-zA-Z0-9]{6,})',s),n
   if n.endswith('.sh'):
    assert b'\r' not in p.read_bytes()
    list(shlex.shlex(s,posix=True))
    assert not re.search(r'\b(?:prune|down|rmi|truncate|DROP|DELETE)\b|volume rm|--volumes|rm -[rf]*r|\bsource \.env|\.\./ad-',s),n
    assert not any('ad-'+other+'/' in s for other in sites if other!=site)
  d=Path(tmp)/root/'deploy'
  env=dict(l.split('=',1) for l in (d/'.env.example').read_text().splitlines() if l and not l.startswith('#'))
  cfg=(d/'compose.yaml').read_text()
  assert set(re.findall(r'\$\{([A-Z_]+)',cfg))<=env.keys()
  assert all(not env[k] for k in ('INTERNAL_KEY','DB_PASSWORD','MYSQL_ROOT_PASSWORD','AD_IDENTITY_KEY') if k in env)
  assert (d/'init.sql').read_bytes()==(base.parent/root/'deploy/init.sql').read_bytes()
  assert 'site='+site+'\n' in (d/'common.sh').read_text(encoding='utf8')
  assert all((d/f).exists() for f in ['../Dockerfile','../backend/pom.xml','../view/index.html','nginx/https.conf.template','nginx/bootstrap.conf.template','Dockerfile.nginx','prepare.sh','smoke-test.py'])
  print('PASS',site,len(env),hashlib.sha256(out.read_bytes()).hexdigest())
