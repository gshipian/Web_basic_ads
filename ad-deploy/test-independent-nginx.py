"""Read-only HTTPS deployment smoke test (login creates only a Session)."""
import argparse
import base64
import getpass
import http.cookiejar
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit

CATALOGS = dict(shop='products', platform='content', news='articles', feed='posts')
ACCOUNTS = dict(shop=('shop-admin', 'admin'), platform=('admin', 'admin'),
                news=('news', 'publisher'), feed=('feed', 'publisher'))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', required=True, choices=CATALOGS)
    parser.add_argument('--url', required=True, help='https://your-domain, no path')
    parser.add_argument('--gateway-user', default='demo')
    parser.add_argument('--account', help='Override the seeded account username')
    args = parser.parse_args()
    base = args.url.rstrip('/')
    url = urlsplit(base)
    if url.scheme != 'https' or not url.hostname or url.path or url.query or url.fragment or url.username:
        parser.error('Use a real HTTPS origin, without credentials or a path')
    gateway_password = getpass.getpass('Nginx demo password: ')
    password = getpass.getpass('Website account password: ')
    account, role = ACCOUNTS[args.site]
    account = args.account or account
    gateway = 'Basic ' + base64.b64encode(f'{args.gateway_user}:{gateway_password}'.encode()).decode()
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPCookieProcessor(jar))
    anonymous = urllib.request.build_opener(NoRedirect())
    checks = []

    def call(path, expect, *, method='GET', data=None, authorized=True, session=True,
             headers=None, origin=None, target=None):
        h = dict(headers or {})
        if authorized:
            h['Authorization'] = gateway
        if origin:
            h['Origin'] = origin
        if data is not None:
            h['Content-Type'] = 'application/json'
            data = json.dumps(data).encode()
        request = urllib.request.Request((target or base) + path, data=data, headers=h, method=method)
        try:
            response = (opener if session else anonymous).open(request, timeout=35)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            payload = response.read()
            assert response.status == expect, (path, response.status, expect, payload[:250])
            return response.headers, payload

    def passed(label):
        checks.append(label)
        print('PASS', label, flush=True)

    h, _ = call('/', 301, authorized=False, session=False, target='http://' + url.netloc)
    assert h['Location'] == base + '/', h['Location']
    passed('HTTP redirects to valid HTTPS')
    call('/', 401, authorized=False, session=False)
    passed('public demo is protected by Nginx')
    for path in ('/', '/index.html', '/app.js', '/style.css'):
        h, body = call(path, 200)
        assert 'no-cache' in h.get('Cache-Control', '') and body, path
    hero = dict(shop='market', platform='creative', news='news', feed='moments')[args.site]
    for asset in ('/assets/' + hero + '.webp', '/assets/digital.svg'):
        _, image = call(asset, 200)
        if asset.endswith('.webp'):
            assert image[:4] == b'RIFF' and image[8:12] == b'WEBP', asset
        else:
            assert b'<svg' in image[:1024], asset
    passed('static resources and cache revalidation')
    h, body = call('/api/session', 200, origin=base)
    assert json.loads(body)['site'] == args.site
    assert 'no-store' in h.get('Cache-Control', '')
    passed('correct Servlet site and API cache policy')
    h, _ = call('/api/session', 204, method='OPTIONS', authorized=False, session=False, origin=base)
    assert h.get('Access-Control-Allow-Origin') == base
    assert h.get('Access-Control-Allow-Credentials') == 'true'
    call('/api/session', 403, origin='https://untrusted.invalid')
    passed('Servlet CORS and unauthorized origin')
    path = '/api/' + CATALOGS[args.site]
    call(path, 403 if args.site == 'platform' else 200)
    passed('anonymous site-specific catalogue access')
    h, _ = call('/api/session', 201, method='POST', origin=base,
                data={'username': account, 'password': password})
    cookie = next((c for c in h.get_all('Set-Cookie', []) if c.startswith('JSESSIONID=')), '')
    assert all(flag in cookie.lower() for flag in ('secure', 'httponly', 'samesite=lax')), cookie
    _, body = call('/api/session', 200, origin=base)
    cfg = json.loads(body)
    assert cfg['user'] == account and cfg['role'] == role and 'phone' not in cfg, cfg
    call(path, 200)
    passed('login, secure Session cookie, seed role and database read')
    call('/_internal/api/session', 404, session=False, authorized=False)
    if args.site == 'platform':
        call('/_internal/api/ads', 403, method='POST', data={}, session=False, authorized=False)
        call('/api/ads', 403, method='POST', data={}, session=False,
             headers={'X-Site': 'shop', 'X-Key': 'fake', 'X-Shop-Account': 'merchant'})
    elif args.site == 'shop':
        call('/_internal/api/shop-advertiser-authorization', 403, session=False, authorized=False)
        call('/api/shop-advertiser-authorization', 403, session=False,
             headers={'X-Site': 'platform', 'X-Key': 'fake', 'X-Shop-Account': 'merchant'})
    passed('internal path restrictions; no access with forged public identity')
    call('/api/session', 204, method='DELETE', origin=base)
    _, body = call('/api/session', 200)
    assert not json.loads(body)['user']
    passed('logout invalidates Session')
    print(f'{len(checks)}/{len(checks)} single-site smoke checks passed; cross-site operations NOT tested.')


if __name__ == '__main__':
    main()
