"""Export four source-only packages, excluding other sites, secrets and runtime data."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
SITES = ('shop', 'platform', 'news', 'feed')
DEPLOY_FILES = ('.env.example', 'compose.yaml', 'Dockerfile.nginx', 'init.sql',
                'prepare.sh', 'README.md', 'nginx/bootstrap.conf.template',
                'nginx/https.conf.template')
DETAILS = {
    'shop': ('电商平台', 'shop-admin',
             '商城访问广告平台：`PLATFORM_URL=https://广告平台域名`、`PLATFORM_INTERNAL=https://广告平台域名/_internal`；`PEER_PLATFORM_IP` 是广告平台服务器的实际出口 IP，用于商城身份核验回调。单站时保留默认拒绝地址。',
             '注册普通用户和商家、管理员审核申请、拒绝/禁用/恢复、商品新增和管理、不同商家商品隔离。'),
    'platform': ('广告平台', 'admin',
                 '广告平台回查商城：`SHOP_URL=https://商城域名`、`SHOP_INTERNAL=https://商城域名/_internal`；`PEER_SHOP_IP`、`PEER_NEWS_IP`、`PEER_FEED_IP` 分别为三台对端实际出口 IP。`AD_IDENTITY_KEY` 可单独保留原兴趣标识密钥。',
                 '管理员查询、审核和管理已有广告及广告位，查询报表；商城未部署时提交新广告必须拒绝。'),
    'news': ('新闻网站', 'news',
             '媒体访问广告平台：`PLATFORM_URL=https://广告平台域名`、`PLATFORM_INTERNAL=https://广告平台域名/_internal`、`SHOP_URL=https://商城域名`；本站没有入站内部接口。',
             '新闻阅读，媒体账号发布、修改、下架新闻；游客与用户权限有区别。'),
    'feed': ('社区网站', 'feed',
             '媒体访问广告平台：`PLATFORM_URL=https://广告平台域名`、`PLATFORM_INTERNAL=https://广告平台域名/_internal`、`SHOP_URL=https://商城域名`；本站没有入站内部接口。',
             '社区内容浏览，媒体账号发布、编辑、下架帖子；游客与用户权限有区别。'),
}


def refresh_readmes():
    template = (ROOT / 'ad-deploy/independent-site-readme.template.md').read_text(encoding='utf-8')
    for site, (name, seed, peer, business) in DETAILS.items():
        content = template
        for key, value in dict(SITE=site, SITE_NAME=name, SEED=seed,
                               PEER_CONFIG=peer, BUSINESS_TEST=business).items():
            content = content.replace('@' + key + '@', value)
        (ROOT / f'ad-{site}/deploy/README.md').write_text(content, encoding='utf-8', newline='\n')


def source_files(site):
    base = ROOT / ('ad-' + site)
    files = [base / path for path in ('Dockerfile', '.dockerignore', '.gitignore',
                                      'README.md', 'backend/pom.xml')]
    for folder in ('backend/src', 'view'):
        files.extend(sorted(p for p in (base / folder).rglob('*') if p.is_file()))
    files.extend(base / 'deploy' / path for path in DEPLOY_FILES)
    for path in files:
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(base.resolve()):
            raise ValueError(f'Not a regular file inside this site: {path}')
        if any(part in ('.env', '.git', 'target', 'runtime', 'backups', '__pycache__')
               for part in path.relative_to(base).parts):
            raise ValueError(f'Unexpected private/runtime path: {path}')
    return base, files


def export(output):
    output.mkdir(parents=True, exist_ok=True)
    for site in SITES:
        base, files = source_files(site)
        artifact = output / f'{base.name}-deploy.zip'
        with ZipFile(artifact, 'w', compression=ZIP_DEFLATED) as archive:
            for file in files:
                archive.write(file, f'{base.name}/{file.relative_to(base).as_posix()}')
            archive.write(ROOT / 'ad-deploy/test-independent-nginx.py',
                          f'{base.name}/deploy/smoke-test.py')
        with ZipFile(artifact) as archive:
            assert archive.testzip() is None
        print(f'{artifact}: {len(files) + 1} files, {artifact.stat().st_size:,} bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'ad-deploy/independent-packages')
    parser.add_argument('--refresh-readmes', action='store_true', help='Regenerate per-site manuals from the common template')
    args = parser.parse_args()
    if args.refresh_readmes:
        refresh_readmes()
    export(args.output.resolve())
