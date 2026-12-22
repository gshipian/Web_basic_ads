from copy import copy
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib, subprocess, tempfile

base = Path(__file__).resolve().parent
out = base / 'quick-http-final-uninstall'
out.mkdir(exist_ok=True)
script = (base / 'uninstall.sh').read_bytes().replace(b'\r\n', b'\n')
hashes = []
with tempfile.TemporaryDirectory() as tmp:
    files = []
    for site in ('shop', 'platform', 'news', 'feed'):
        prefix = f'ad-{site}/deploy/'
        name = f'ad-{site}-quick-http-final.zip'
        note = f"""

## 双重确认卸载

临时停站运行 `sh stop.sh`。卸载前如需留存数据，运行 `sh backup.sh` 并把备份复制到安全位置。
在本机 Linux 的 deploy 目录执行 `sh uninstall.sh`，核对域名和容器后输入 `ads-{site}`。

- 保留数据库时按回车，再输入 `KEEP ads-{site}`。保留原 .env，重新部署用 `sh deploy.sh`。
- 永久清库时输入 `DELETE`，再输入 `DELETE ads-{site}`。该操作无法撤销。

确认前可按 Ctrl+C 退出。脚本只移除本站 Compose 容器、默认网络、本站两个镜像标签和明确选择删除的数据卷。
部署文件、配置、备份、ZIP、证书、基础镜像及构建缓存均保留。同一 Docker 主机上的同名项目共用资源，请核实目标。
"""
        with ZipFile(base / 'quick-http-final' / name) as src:
            assert src.testzip() is None and prefix+'uninstall.sh' not in src.namelist()
            assert f'site={site}\n'.encode() in src.read(prefix+'common.sh')
            with ZipFile(out / name, 'w') as dst:
                for item in src.infolist():
                    body = src.read(item)
                    if item.filename == prefix+'README.md':
                        body += note.encode()
                    dst.writestr(copy(item), body)
                item = ZipInfo(prefix+'uninstall.sh')
                item.create_system = 3
                item.external_attr = 0o100755 << 16
                dst.writestr(item, script, compress_type=ZIP_DEFLATED)
            with ZipFile(out / name) as z:
                assert z.testzip() is None and z.namelist() == src.namelist()+[prefix+'uninstall.sh']
                assert [n for n in src.namelist() if z.read(n)!=src.read(n)] == [prefix+'README.md']
                assert z.read(prefix+'uninstall.sh') == script
                files.append(z.extract(prefix+'uninstall.sh', tmp))
                print(site, len(z.namelist()), 'CRC/diff OK')
        hashes.append(hashlib.sha256((out/name).read_bytes()).hexdigest()+'  '+name)
    ide = Path('C:/Program Files/JetBrains/IntelliJ IDEA 2026.2.3')
    if ide.exists():
        subprocess.run([str(ide/'jbr/bin/java.exe'), '-cp', str(ide/'lib/*')+';'+str(ide/'plugins/sh-plugin/lib/*'), str(base.parent/'.tools/Verify.java'), *files], check=True)
    else:
        for path in files:
            subprocess.run(['sh','-n',path],check=True)
(out/'SHA256SUMS.txt').write_text('\n'.join(hashes)+'\n',encoding='ascii',newline='\n')
