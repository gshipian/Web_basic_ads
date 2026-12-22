"""Static checks; optionally validate Compose models without starting containers."""
import os
import re
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
SITES = ('shop', 'platform', 'news', 'feed')
checks = []


def passed(site, label):
    checks.append((site, label))
    print(f'PASS {site}: {label}')


def sql_statements(path):
    text = path.read_text(encoding='utf-8')
    return [s.strip() for s in re.sub(r'(?m)^--.*$', '', text).split(';') if s.strip()]


def expected_statements():
    result = {site: [] for site in SITES}
    selected = None
    for stmt in sql_statements(ROOT / 'ad-deploy/init.sql'):
        if stmt.startswith(('CREATE DATABASE', 'CREATE USER', 'GRANT ALL')):
            continue
        if stmt.startswith('USE '):
            selected = stmt[4:]
        assert selected in result, stmt
        result[selected].append(stmt)
    return result


def run():
    expected = expected_statements()
    for site in SITES:
        base = ROOT / ('ad-' + site)
        d = base / 'deploy'
        config = (d / 'compose.yaml').read_text(encoding='utf-8')
        http = (d / 'nginx/bootstrap.conf.template').read_text(encoding='utf-8')
        https = (d / 'nginx/https.conf.template').read_text(encoding='utf-8')
        example = (d / '.env.example').read_text(encoding='utf-8')
        statements = sql_statements(d / 'init.sql')
        assert statements[0] == 'SET NAMES utf8mb4', site
        assert statements[1:] == expected[site], site
        assert f'MYSQL_DATABASE: {site}' in config and f'MYSQL_USER: {site}' in config
        assert 'MYSQL_ROOT_PASSWORD: "${MYSQL_ROOT_PASSWORD:?' in config
        assert 'DB_PASSWORD: "${DB_PASSWORD:?' in config
        assert 'db-data:/var/lib/mysql' in config and 'source: ./init.sql' in config
        passed(site, 'UTF-8 init session; remaining database statements identical to original site; isolated database/user/volume')

        services = re.findall(r'^  ([\w-]+):$', config.split('services:', 1)[1].split('\nvolumes:', 1)[0], re.M)
        assert services == ['db', 'app', 'nginx', 'certbot'], services
        assert config.startswith(f'name: ads-{site}\n')
        assert config.count('    ports:') == 1 and ':80:80' in config and ':443:443' in config
        assert 'profiles: ["tools"]' in config
        assert f'jdbc:mysql://db:3306/{site}?' in config
        assert 'build:\n      context: ..' in config and 'dockerfile: deploy/Dockerfile.nginx' in config
        assert 'COPY view/ /usr/share/nginx/html/' in (d / 'Dockerfile.nginx').read_text()
        assert 'caddy' not in config.lower()
        passed(site, 'three runtime services; only gateway ports; same-site build contexts')

        assert http.count('location ') == 2 and 'return 503;' in http and 'proxy_pass' not in http
        assert 'ssl_certificate /etc/letsencrypt/live/${SITE_DOMAIN}/fullchain.pem;' in https
        assert 'return 301 https://${SITE_DOMAIN}$request_uri;' in https
        assert 'auth_basic_user_file /etc/nginx/auth/htpasswd;' in https
        assert 'limit_except OPTIONS' in https and 'proxy_cookie_flags JSESSIONID secure httponly samesite=lax;' in https
        assert 'Cache-Control "no-cache, max-age=0, must-revalidate" always' in https
        assert 'proxy_cache off;' in https
        passed(site, 'bootstrap, HTTPS, public auth, CORS pass-through and cache/cookie configuration')

        public = https.split('location ^~ /api/ {', 1)[1].split('\n    }', 1)[0]
        for header in ('X-Key', 'X-Site', 'X-Phone', 'X-Shop-Account', 'X-Ad-Guest'):
            assert f'proxy_set_header {header} "";' in public
        if site in ('shop', 'platform'):
            relay = https.split('location ~ "^/_internal/api/', 1)[1].split('\n    }', 1)[0]
            assert 'deny all;' in relay and 'rewrite ^/_internal(/api/.*)$ $1 break;' in relay
            assert 'proxy_set_header Cookie "";' in relay and '$http_origin != ""' in relay
            assert '$http_x_key = ""' in relay and 'proxy_set_header X-Key "";' not in relay
            peers = ('PLATFORM',) if site == 'shop' else ('SHOP', 'NEWS', 'FEED')
            for peer in peers:
                assert f'allow ${{PEER_{peer}_IP}};' in relay
                assert f'PEER_{peer}_IP=192.0.2.255' in example
        else:
            assert 'location ~ "^/_internal/api/' not in https
        assert 'location /_internal/ { return 404; }' in https
        passed(site, 'public identity headers stripped; deny-by-default constrained relay routes')

        for secret in ('INTERNAL_KEY', 'DB_PASSWORD', 'MYSQL_ROOT_PASSWORD'):
            assert re.search(rf'^{secret}=$', example, re.M)
        assert 'PLATFORM_INTERNAL=http://platform:8080' not in example
        assert 'SHOP_INTERNAL=http://shop:8080' not in example
        assert 'deploy/.env' in (base / '.dockerignore').read_text()
        assert '/deploy/.env' in (base / '.gitignore').read_text()
        assert '/deploy/runtime/' in (base / '.gitignore').read_text()
        assert 'openssl rand -hex 32' in (d / 'prepare.sh').read_text()
        passed(site, 'no default secrets, peer URLs configurable, runtime excluded')

        database_path = base / 'backend/src/main/java/demo/dao/Database.java'
        assert 'Class.forName("com.mysql.cj.jdbc.Driver")' in database_path.read_text(encoding='utf-8')
        passed(site, 'explicit MySQL JDBC driver load before opening a connection')
        zip_path = ROOT / f'ad-deploy/independent-packages/ad-{site}-deploy.zip'
        if zip_path.exists():
            with ZipFile(zip_path) as z:
                assert z.testzip() is None
                names = z.namelist()
                assert all(n.startswith(f'ad-{site}/') for n in names)
                assert all(not set(n.split('/')) & {'.env', 'runtime', 'backups', 'target', '.git'} for n in names)
                assert f'ad-{site}/deploy/smoke-test.py' in names
                assert z.read(f'ad-{site}/backend/src/main/java/demo/dao/Database.java') == database_path.read_bytes()
                for relative in ('deploy/README.md', 'deploy/init.sql', 'deploy/compose.yaml', 'Dockerfile', 'view/index.html'):
                    assert f'ad-{site}/{relative}' in names
            passed(site, 'ZIP integrity and single-site/no-private-file inventory')

    if shutil.which('docker'):
        env = dict(os.environ, SITE_DOMAIN='demo.example.com', MYSQL_ROOT_PASSWORD='config-check-root-only',
                   DB_PASSWORD='config-check-db-only', INTERNAL_KEY='config-check-no-real-key',
                   PLATFORM_URL='https://platform.invalid', SHOP_URL='https://shop.invalid',
                   PLATFORM_INTERNAL='https://platform.invalid/_internal', SHOP_INTERNAL='https://shop.invalid/_internal',
                   NGINX_MODE='bootstrap')
        for site in SITES:
            subprocess.run(['docker', 'compose', 'config', '--quiet'], cwd=ROOT / f'ad-{site}/deploy', env=env, check=True)
            passed(site, 'Docker Compose model validation (no deployment)')
    else:
        print('SKIP Docker Compose model validation: docker CLI not installed.')
    print(f'{len(checks)} static checks passed. No containers started; runtime/HTTPS/cross-site tests still pending.')


if __name__ == '__main__':
    run()
