"""MerchantAuthorizationFilter HTTP tests: isolated four-site instance only."""
import http.cookies
import json
import os
import sys
import urllib.error
import urllib.request as u
import uuid
from secrets import randbelow

assert os.environ.get('AD_TEST_ISOLATED') == '1'
port = int(os.environ['AD_TEST_BASE_PORT'])
assert port != 19100, 'Never run this test against business data'
bases = {s: f'http://127.0.0.1:{port+i}' for i,s in enumerate(('shop','platform','news','feed'))}

class Client:
    def __init__(self): self.cookies = {}
    def call(self, site, path, method='GET', body=None, expect=200, *, origin=True, headers=None):
        h = {'Cookie': '; '.join(f'{k}={v}' for k,v in self.cookies.items()), **(headers or {})}
        if origin: h['Origin'] = bases[site]
        if body is not None: h['Content-Type'] = 'application/json'
        payload = body if isinstance(body, bytes) else (json.dumps(body,ensure_ascii=False).encode() if body is not None else None)
        request = u.Request(bases[site]+'/api/'+path, data=payload, method=method, headers=h)
        try: r = u.build_opener(u.ProxyHandler({})).open(request, timeout=20)
        except urllib.error.HTTPError as error: r = error
        with r:
            for value in r.headers.get_all('Set-Cookie', []):
                c = http.cookies.SimpleCookie(value)
                for k,v in c.items(): self.cookies[k] = v.value
            data = r.read()
            assert r.status == expect, (site,path,method,expect,r.status,data)
            self.headers = r.headers
            return json.loads(data) if data else None
    def login(self, site, username, password='demo123'):
        return self.call(site,'session','POST',dict(username=username,password=password),201)

def ad_payload(product=1):
    return dict(title='Filter-'+uuid.uuid4().hex[:10],product=str(product),category='数码',
                landing=bases['shop']+'/?product='+str(product),budget=1000)

def denied(client, text, *, data=None, origin=True, headers=None):
    r = client.call('platform','ads','POST',ad_payload() if data is None else data,403,
                    origin=origin,headers=headers)
    assert r['error'] == text, r
    assert client.headers.get('Cache-Control') == 'no-store'
    assert 'Origin' in client.headers.get('Vary','')
    assert client.headers.get('Content-Type','').startswith('application/json')
    if origin:
        assert client.headers.get('Access-Control-Allow-Origin') == bases['platform']
        assert client.headers.get('Access-Control-Allow-Credentials') == 'true'

def passed(label): print('PASS',label,flush=True)

if '--shop-unavailable' in sys.argv:
    merchant = Client(); merchant.login('platform','merchant')
    denied(merchant,'暂时无法核验关联商家身份')
    passed('F12 shop unavailable fails closed, no new ad')
    sys.exit(0)

pa=Client();pa.login('platform','admin')
sa=Client();sa.login('shop','shop-admin')
before=len(pa.call('platform','ads'))
guest=Client();denied(guest,'请使用对应角色登录',data=b'not JSON')
passed('F01 guest rejected before request body is parsed')
user=Client();user.login('platform','user1')
denied(user,'请使用对应角色登录');passed('F02 ordinary user rejected')
denied(pa,'请使用对应角色登录');passed('F03 platform admin cannot create ads')

tag=uuid.uuid4().hex[:10]
pn='filter-ad-'+tag;sn='filter-shop-'+tag;phone='196'+str(randbelow(100000000)).zfill(8)
pa.call('platform','members','POST',dict(username=pn,phone=phone,password='test1234',role='merchant'),201)
advertiser=Client();advertiser.login('platform',pn,'test1234')
denied(advertiser,'请先关联电商平台商家账户')
assert advertiser.call('platform','ads') == []
passed('F04 unlinked merchant denied; existing GET still allowed')
for h in ({'X-Site':'shop'}, {'X-Site':'shop','X-Key':'fake','X-Shop-Account':'merchant'},
          {'X-Shop-Account':'merchant'}, {'X-Site':'news','X-Key':'fake'}, {'X-Key':'fake'}):
    denied(advertiser,'无效的站间请求',origin=False,headers=h)
denied(advertiser,'无效的站间请求',headers={'X-Site':'shop','X-Key':'fake','X-Shop-Account':'merchant'})
assert len(pa.call('platform','ads'))==before
passed('F05 all six forged relay variants denied without inserting an ad')
shop=Client()
shop.call('shop','accounts','POST',dict(username=sn,phone=phone,password='test1234',confirmPassword='test1234',role='merchant'),201)
shop.login('shop',sn,'test1234')
denied(advertiser,'请先关联电商平台商家账户')
aid=shop.call('shop','merchant-applications/me')['id']
sa.call('shop',f'merchant-applications/{aid}/approval','PUT',dict(status='approved',reason='filter test'),204)
shop.login('shop',sn,'test1234')
prod=shop.call('shop','products','POST',dict(title='Filter product',category='数码',body='test',price='1.00'),201)['id']
# Both independently authorized roles and the actual account password are required.
shop.call('shop','shop-advertisers','POST',dict(username=pn,password='test1234'),204)
shop.call('shop','shop-advertisers','POST',dict(username=pn,password='test1234'),204)
payload=ad_payload(prod)
direct=advertiser.call('platform','ads','POST',payload,201)['id']
assert advertiser.call('platform',f'ads/{direct}')['title']==payload['title']
passed('F06 linked approved merchant succeeds; Servlet receives intact JSON')
relay=shop.call('shop','ads','POST',dict(product=prod,title='Filter relay '+tag,budget=1000),201)['id']
assert {direct,relay} <= {a['id'] for a in advertiser.call('platform','ads')}
passed('F07 genuine shop relay succeeds through original Servlet')
sa.call('shop','accounts/status','PUT',dict(phone=phone,action='disable'),204)
denied(advertiser,'关联的电商商家未启用或不具有商家权限')
shop.call('shop','ads','POST',dict(product=prod,title='denied',budget=1000),403)
passed('F08 disabled linked merchant denied via both entry points')
assert advertiser.call('platform',f'ads/{direct}')['id']==direct
pa.call('platform',f'ads/{direct}/approval','PUT',dict(approved=1,reason='test'),204)
assert advertiser.call('platform',f'ads/{direct}')['approved']==1
assert isinstance(advertiser.call('platform','stats'),list)
advertiser.call('platform','ads','OPTIONS',expect=204)
assert 'POST' in advertiser.headers.get('Allow','')
passed('F09 existing GET, approval, stats and OPTIONS unchanged')
sa.call('shop','accounts/status','PUT',dict(phone=phone,action='enable'),204)
advertiser.call('platform','ads','POST',ad_payload(prod),201)
pa.call('platform','members?username='+pn,'PATCH',dict(enabled=0),204)
denied(advertiser,'需要已启用的平台广告商账号')
pa.call('platform','members?username='+pn,'PATCH',dict(enabled=1),204)
denied(advertiser,'请使用对应角色登录')
advertiser.login('platform',pn,'test1234')
passed('F10 restored shop can submit; stale disabled platform merchant denied')
sa.call('shop','accounts?phone='+phone,'DELETE',expect=204)
denied(advertiser,'关联的电商商家未启用或不具有商家权限')
assert len(pa.call('platform','ads')) == before+3
passed('F11 deleted shop denied; failed requests created zero ad records')
print('PASS 11 focused checks',flush=True)
