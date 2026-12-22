from pathlib import Path
from zipfile import ZipFile
import re, tempfile,subprocess,hashlib
here=Path(__file__).resolve().parent
ide=Path('C:/Program Files/JetBrains/IntelliJ IDEA 2026.2.3')
with tempfile.TemporaryDirectory() as tmp:
 files=[]
 for f in here.glob('ad-*-quick-http.zip'):
  site=f.name.split('-')[1];root='ad-'+site+'/'
  z=ZipFile(f);o=ZipFile(here.parent/'quick-final'/f'ad-{site}-deploy-final.zip')
  assert z.testzip() is None and all(n.startswith(root) and '..' not in n for n in z.namelist())
  z.extractall(tmp)
  d=Path(tmp)/root/'deploy'
  files.extend(str(p) for p in [*d.glob('*.sh'),d/'compose.yaml'])
  assert len(list(d.glob('*.sh')))==6
  def read(n):return (d/n).read_text(encoding='utf8')
  env=dict(l.split('=',1) for l in read('.env.example').splitlines() if l and not l.startswith('#'))
  c=read('compose.yaml')
  assert set(re.findall(r'\$\{(\w+)',c))<=env.keys()
  assert re.findall(r'^  (\w+):$',c.split('\nvolumes:')[0],re.M)==['db','app','nginx']
  assert c.count('ports:')==1 and ':80:80' in c and 'http://${SITE_DOMAIN}' in c and 'db-data:/var/lib/mysql' in c
  for n in z.namelist():
   assert (Path(tmp)/n).read_bytes()==z.read(n)
   if '/deploy/' not in n or n.endswith(('common.sh','backup.sh','init.sql','Dockerfile.nginx')):assert z.read(n)==o.read(n)
   if '/deploy/' in n:assert not re.search('https|certbot|letsencrypt|acme|443|ssl_certificate|privkey|fullchain|NGINX_MODE|bootstrap|证书',z.read(n).decode(),re.I),n
   assert not re.search(r'/(runtime/|backups/|\.env$)|\.(pem|key|log)$',n)
  t=read('nginx/http.conf.template')
  old=o.read(root+'deploy/nginx/https.conf.template').decode()
  assert t[t.index('    root /usr/share'):]==old[old.index('    root /usr/share'):].replace('JSESSIONID secure httponly','JSESSIONID httponly')
  assert t.count('listen ')==1 and 'listen 80;' in t and t.count('{')==t.count('}') and 'proxy_pass http://app:8080;' in t and 'auth_basic_user_file' in t
  assert 'JSESSIONID httponly samesite=lax;' in t and 'return 301' not in t
  assert 'SET NAMES utf8mb4;' in read('init.sql') and 'USE '+site+';' in read('init.sql')
  assert all(k in read('deploy.sh') for k in ['dc config --quiet','dc up -d --build db app','sh check.sh'])
  compile(read('smoke-test.py'),'smoke-test.py','exec')
  assert read('smoke-test.py').count("    passed('")==8
  print('PASS',site,len(z.namelist()),'env',len(env),'diff',len([n for n in z.namelist() if n not in o.namelist() or z.read(n)!=o.read(n)]))
 assert len(files)==28
 if (ide/'jbr/bin/java.exe').exists():
  r=subprocess.run([str(ide/'jbr/bin/java.exe'),'-cp',str(ide/'lib/*')+';'+str(ide/'plugins/sh-plugin/lib/*'),str(here.parents[1]/'.tools/Verify.java'),*files],stdout=subprocess.PIPE,check=True)
  print('Shell',r.stdout.count(b'parsed '),'YAML',r.stdout.count(b'yaml '))
  assert r.stdout.count(b'parsed ')==24 and r.stdout.count(b'yaml ')==4
 else:
  import yaml
  for file in files:
   if file.endswith('.yaml'):
    yaml.safe_load(Path(file).read_bytes())
   else:
    subprocess.run(['sh','-n',file],check=True)

