"""Supplemental regression assertions. Only run against an isolated test instance."""
import base64, http.cookiejar, json, os, pathlib, urllib.error, urllib.request, uuid
from collections import Counter

port=int(os.environ['AD_TEST_BASE_PORT'])
assert os.environ.get('AD_TEST_ISOLATED')=='1' and port != 19100, 'Use an explicitly isolated instance'
root=pathlib.Path(os.environ['AD_TEST_RUN_DIRECTORY'])
sites={name:f'http://127.0.0.1:{port+i}' for i,name in enumerate(('shop','platform','news','feed'))}
class Client:
    def __init__(self):
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(self,site,path,method='GET',data=None,status=200,raw=False):
        headers={'Origin':sites[site]}
        if data is not None: headers['Content-Type']='application/json'
        req=urllib.request.Request(sites[site]+'/api/'+path,data=None if data is None else json.dumps(data).encode(),headers=headers,method=method)
        try: response=self.opener.open(req,timeout=10)
        except urllib.error.HTTPError as err: response=err
        with response:
            body=response.read()
            assert response.status==status,(site,path,response.status,body[:300])
            if raw:return body,response.headers
            return json.loads(body) if body else None
    def login(self,site,username):
        self.request(site,'session','POST',{'username':username,'password':'demo123'},201)
        assert self.request(site,'session')['user']==username

shop=Client();shop.login('shop','merchant')
admin=Client();admin.login('platform','admin')
news=Client();news.login('news','news-user1')
feed=Client();feed.login('feed','feed-user1')
guest=Client()
ads=admin.request('platform','ads')
assert len(ads)>3 and any(a['title'].startswith('Eligibility-') for a in ads)
assert len(admin.request('platform','profiles'))>0
stats=admin.request('platform','stats')
assert sum(a['spent'] for a in ads)==sum(s['cents'] for s in stats)>0
print('PASS restart retains approved ads, interests and nonzero balanced billing',len(ads))

fixture=pathlib.Path(os.environ['AD_TEST_IMAGE']).read_bytes()
picture=base64.urlsafe_b64encode(fixture).decode().rstrip('=')
pid=shop.request('shop','products','POST',{'title':'Image regression '+uuid.uuid4().hex[:8],'category':'Furniture','price':'12.34','body':'image fixture','picture':picture},201)['id']
try:
    product=guest.request('shop',f'products/{pid}')
    assert product['price_cents']==1234 and product['has_image']
    body,headers=guest.request('shop',f'products/{pid}/image',raw=True)
    assert body==fixture and headers.get('Content-Type').startswith('image/jpeg')
    shop.request('shop',f'products/{pid}','PATCH',{'active':0},204)
    guest.request('shop',f'products/{pid}/image',status=404)
    body,_=shop.request('shop',f'products/{pid}/image?manage=1',raw=True)
    assert body==fixture
finally:
    shop.request('shop',f'products/{pid}','DELETE',status=204)
print('PASS image upload, price and image access control')

slots=admin.request('platform','slots')
try:
    for s in slots:admin.request('platform','slots/'+s['site'],'PUT',{'name':s['name'],'active':0},204)
    for s in ('news','feed'):
        guest.request(s,'ad-deliveries','POST',{'site':s},204)
finally:
    for s in slots:admin.request('platform','slots/'+s['site'],'PUT',{'name':s['name'],'active':s['active']},204)
print('PASS no ad available returns 204; slot state restored')

for s,c in (('shop',shop),('platform',admin),('news',news),('feed',feed)):
    c.request(s,'ui-events','POST',{'type':'view','target':'home'},204)
    guest.request(s,'ui-events','POST',{'type':'view','target':'home'},403)
    c.request(s,'session')
import re, time
time.sleep(.3)
for s in sites:
    logs=(root/s/'logs'/'error.log').read_bytes().decode('utf-8',errors='replace')
    assert f'UI site={s}' in logs and f'HTTP site={s} method=POST path=/api/ui-events status=403' in logs,s
    assert set(re.findall(r'HTTP site=(\w+)',logs))=={s},s
    assert set(re.findall(r'UI site=(\w+)',logs))=={s},s
    print('PASS separate filter logs:',s)