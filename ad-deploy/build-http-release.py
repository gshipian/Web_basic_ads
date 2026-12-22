from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib,xml.etree.ElementTree as ET, tempfile,subprocess,re
base=Path(__file__).resolve().parent
out=base/'quick-http-final'
out.mkdir(exist_ok=True)
settings=b"""<settings xmlns="http://maven.apache.org/SETTINGS/1.0.0">
  <mirrors>
    <mirror>
      <id>aliyun</id>
      <name>Aliyun Maven Repository</name>
      <url>https://maven.aliyun.com/repository/public</url>
      <mirrorOf>central</mirrorOf>
    </mirror>
  </mirrors>
</settings>
"""
run=r"""COPY settings.xml /build/settings.xml
RUN --mount=type=cache,id=classroom-@SITE@-m2,target=/root/.m2/repository,sharing=locked \
    mvn -B -s /build/settings.xml -Dmaven.artifact.threads=1 clean package || \
    (echo 'Retrying Maven with mirror in 5s'; sleep 5; mvn -B -U -s /build/settings.xml -Dmaven.artifact.threads=1 clean package) || \
    (echo 'Last attempt with default Maven Central'; mvn -B -U -Dmaven.artifact.threads=1 clean package)"""
extra="""
## 构建与演示注意事项（HTTP 最终包）
需要启用 BuildKit 的 Docker 和 Compose v2。settings.xml 仅供构建阶段使用。首次从阿里云镜像单线程下载，失败等 5 秒强制更新重试，再失败改用基础镜像默认 Maven 仓库，最多三次。重试针对整个 Maven 命令，编译错误也会重复，请查看第一次错误。各站独立缓存 Maven repository，不包含离线依赖。构建下载仍使用加密连接，站点只监听 HTTP。
同一域名曾运行加密版时，若登录后立即变成游客，先用全新无痕窗口复测，再只清理该测试域名的旧 JSESSIONID 后登录。不要禁用浏览器安全保护。确认登录后刷新仍显示用户名。广告平台未运行时，媒体站广告请求可能失败，不代表登录失败。
"""
hashes=[]
with tempfile.TemporaryDirectory() as tmp:
 files=[]
 for site in ['shop','platform','news','feed']:
  root=f'ad-{site}/'
  name=f'ad-{site}-quick-http.zip'
  with ZipFile(base/'quick-http'/name) as src:
   data={n:src.read(n) for n in src.namelist()}
   assert src.testzip() is None
   assert data[root+'Dockerfile'].count(b'RUN mvn -q clean package')==1
   data[root+'Dockerfile']=data[root+'Dockerfile'].replace(b'RUN mvn -q clean package',run.replace('@SITE@',site).encode())
   data[root+'settings.xml']=settings
   data[root+'deploy/README.md']=data[root+'deploy/README.md'].replace(name.encode(),name.replace('.zip','-final.zip').encode())+extra.encode()
   data[root+'deploy/deploy.sh']=data[root+'deploy/deploy.sh'].replace(b'../Dockerfile ../.dockerignore',b'../Dockerfile ../settings.xml ../.dockerignore')
   target=out/name.replace('.zip','-final.zip')
   with ZipFile(target,'w') as z:
    for n,b in data.items():
     i=ZipInfo(n);i.create_system=3;i.external_attr=(0o100755 if n.endswith('.sh') else 0o100644)<<16
     z.writestr(i,b,compress_type=ZIP_DEFLATED)
   with ZipFile(target) as z:
    assert z.testzip() is None
    z.extractall(tmp)
    assert set(z.namelist())-set(src.namelist())=={root+'settings.xml'}
    assert {n for n in src.namelist() if src.read(n)!=z.read(n)}=={root+x for x in ('Dockerfile','deploy/README.md','deploy/deploy.sh')}
    for n in data:
     assert data[n]==(Path(tmp)/n).read_bytes()
     assert not re.search(r'/(runtime/|backups/|\.env$)|\.(pem|key|log|bak)$',n)
    d=Path(tmp)/root/'deploy'
    ET.parse(d.parent/'settings.xml')
    assert 'COPY settings.xml' in (d.parent/'Dockerfile').read_text() and '../settings.xml' in (d/'deploy.sh').read_text(encoding='utf8')
    files.extend(str(p) for p in [*d.glob('*.sh'),d/'compose.yaml'])
    compile((d/'smoke-test.py').read_bytes(),'smoke-test.py','exec')
    assert 'listen 80;' in (d/'nginx/http.conf.template').read_text(encoding='utf8')
    print(site,len(data),target.stat().st_size)
    hashes.append(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name)
 ide=Path('C:/Program Files/JetBrains/IntelliJ IDEA 2026.2.3')
 cmd=Path(tmp)/'build.sh'
 cmd.write_text(run.split('locked ',1)[1],encoding='utf8')
 if (ide/'jbr/bin/java.exe').exists():
  r=subprocess.run([str(ide/'jbr/bin/java.exe'),'-cp',str(ide/'lib/*')+';'+str(ide/'plugins/sh-plugin/lib/*'),str(base.parent/'.tools/Verify.java'),*files,str(cmd)],stdout=subprocess.PIPE,check=True)
  print(r.stdout.count(b'parsed '),r.stdout.count(b'yaml '))
  assert r.stdout.count(b'parsed ')==25 and r.stdout.count(b'yaml ')==4
 else:
  import yaml
  for file in [*files,str(cmd)]:
   if file.endswith('.yaml'):
    yaml.safe_load(Path(file).read_bytes())
   else:
    subprocess.run(['sh','-n',file],check=True)

(out/'SHA256SUMS.txt').write_text('\n'.join(hashes)+'\n',encoding='ascii',newline='\n')
