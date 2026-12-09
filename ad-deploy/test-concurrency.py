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
import urllib.parse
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

    def request(self,site,path,data=None,status=200):
        req=urllib.request.Request(SITES[site]+path,
            data=urllib.parse.urlencode(data).encode() if data is not None else None,
            headers={'Origin':SITES[site],'Cookie':'; '.join(f'{k}={v}' for k,v in self.cookies.items())})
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
        self.request('platform','/api/config')
        self.request('platform','/api/login',{'username':username,'password':'demo123'})
        for site in ['shop','news','feed']:
            self.request(site,'/api/config')
            link=self.request('platform','/api/authorize?'+urllib.parse.urlencode({'target':SITES[site]}))['url']
            self.request(site,'/api/callback?'+urllib.parse.urlsplit(link).query,status=302)
            assert self.request(site,'/api/config')['user']==username
        # Subsequent requests only use the local website's authenticated session.
        self.cookies.pop('AD_PLATFORM',None)
        self.cookies.pop('visitor',None)

def scenario(index,authenticated):
    client=Visitor()
    product=(index%2)+1 if authenticated else (index%3)+1
    category={1:'数码',2:'运动',3:'食品'}[product]
    for site in SITES:
        assert '<html' in client.request(site,'/').lower()
    assert len(client.request('shop','/api/content'))>=3
    if authenticated:
        client.login('user'+str(product))
        client.request('shop','/api/relay',{'action':'browse','product':product,'category':category})
    else:
        client.request('platform','/api/browse',{'product':product,'category':category,'anonymous':1})
    for site in ['news','feed']:
        ad=(client.request(site,'/api/relay',{'action':'ad','site':site}) if authenticated else
            client.request('platform','/api/ad?'+urllib.parse.urlencode({'site':site,'anonymous':1})))
        assert str(ad['product'])==str(product),('interest leaked',index,product,ad)
        for event in ['view','click','view','click']:
            values={'id':ad['delivery'],'type':event}
            if authenticated:
                client.request(site,'/api/relay',{'action':'event',**values})
            else:
                client.request('platform','/api/event',{**values,'anonymous':1})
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
    result={'tested_at_utc':datetime.now(timezone.utc).isoformat(),
        'anonymous':phase(20,False),'authenticated':phase(10,True),
        'scope':'Local HTTP, independent cookie stores, two media, interest assertions and duplicate events. Not maximum capacity or browser third-party-cookie validation.'}
    target=Path(__file__).with_name('concurrency-result.json')
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True,indent=2))
