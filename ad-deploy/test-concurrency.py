"""Small real HTTP concurrency check, not a server capacity benchmark.

Each virtual visitor has its own cookie dictionary. Browser cookie policies are
outside this test; actual browser navigation is checked separately.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import http.cookies
import os
import json
import statistics
import time
import urllib.error
import urllib.request

BASE_PORT=int(os.environ.get('AD_TEST_BASE_PORT','19100'))
SITES={name:f'http://127.0.0.1:{BASE_PORT+i}' for i,name in enumerate(['shop','platform','news','feed'])}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Visitor:
    def __init__(self):
        self.cookies={}
        self.latencies=[]
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

    def request(self,site,path,data=None,status=None,method=None):
        method=method or ('POST' if data is not None else 'GET')
        status=status if status is not None else {'POST':201,'PUT':204}.get(method,200)
        headers={'Origin':SITES[site],'Cookie':'; '.join(f'{k}={v}' for k,v in self.cookies.items())}
        if data is not None:
            headers['Content-Type']='application/json'
        req=urllib.request.Request(SITES[site]+path,
            data=json.dumps(data,ensure_ascii=False).encode() if data is not None else None,
            headers=headers,method=method)
        started=time.perf_counter()
        try:
            response=self.opener.open(req,timeout=20)
        except urllib.error.HTTPError as error:
            response=error
        with response:
            text=response.read().decode('utf-8')
            assert response.status==status,(site,path,response.status,text)
            for value in response.headers.get_all('Set-Cookie',[]):
                for key,cookie in http.cookies.SimpleCookie(value).items():
                    self.cookies[key]=cookie.value
            self.latencies.append((time.perf_counter()-started)*1000)
            return json.loads(text) if text.startswith(('{','[')) else text

    def login(self,username):
        names={'shop':username,'news':'news-'+username,'feed':'feed-'+username}
        for site,name in names.items():
            self.request(site,'/api/session',{'username':name,'password':'demo123'})
            assert self.request(site,'/api/session')['user']==name
        assert self.request('platform','/api/session')['user']==''

def scenario(index,authenticated):
    client=Visitor()
    product=(index%2)+1
    for site in SITES:
        assert '<html' in client.request(site,'/').lower()
    assert len(client.request('shop','/api/products'))>=3
    if authenticated:
        client.login('user'+str(product))
        client.request('shop','/api/browsing-events',{'product':product})
    else:
        client.request('shop','/api/browsing-events',{'product':product},status=403)
        client.request('platform','/api/content',status=403)
        client.request('platform','/api/ad-deliveries',{'site':'news'},status=403)
    for site in ['news','feed']:
        ad=client.request(site,'/api/ad-deliveries',{'site':site})
        if authenticated:
            assert str(ad['product'])==str(product),('interest leaked',index,product,ad)
        else:
            assert ad['reason']=='通用广告',ad
        for event in ['impression','click','impression','click']:
            client.request(site,f"/api/ad-deliveries/{ad['delivery']}/{event}",method='PUT')
    return client.latencies

def phase(users,authenticated):
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=users) as pool:
        rows=list(pool.map(lambda i:scenario(i,authenticated),range(users)))
    latencies=sorted(value for row in rows for value in row)
    return {'simultaneous_workers':users,'completed_visitors':len(rows),'requests':len(latencies),
        'duration_seconds':round(time.perf_counter()-start,3),'errors':0,
        'request_latency_ms':{'median':round(statistics.median(latencies),2),
        'p95':round(latencies[min(len(latencies)-1,int(len(latencies)*.95))],2)}}

if __name__=='__main__':
    count=int(os.environ.get('AD_TEST_CONCURRENCY','20'))
    result={'tested_at_utc':datetime.now(timezone.utc).isoformat(),
        'anonymous':phase(count,False),'authenticated':phase(count,True),
        'scope':'Local HTTP, independent cookie stores, two media, interest assertions and duplicate events. Not maximum capacity or browser third-party-cookie validation.'}
    target=Path(__file__).with_name('concurrency-result.json')
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2))
