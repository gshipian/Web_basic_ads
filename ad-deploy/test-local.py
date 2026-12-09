"""HTTP integration checks against four real Tomcat instances and isolated MySQL.
The HTTP client stores server cookies; this does not test browser cookie policy.
"""
import urllib.request as u, urllib.parse as p, urllib.error, json, http.cookies, uuid
import os
from secrets import randbelow
from concurrent.futures import ThreadPoolExecutor
BASE_PORT=int(os.environ.get('AD_TEST_BASE_PORT','19100'))
BASE={s:f'http://127.0.0.1:{BASE_PORT+i}' for i,s in enumerate(['shop','platform','news','feed'])}
CATALOG={'shop':'products','platform':'content','news':'articles','feed':'posts'}
class NoRedirect(u.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
class Client:
 def __init__(self):self.cookies={}
 def call(self,site,path,data=None,expect=None,method=None,origin=None):
  method=method or ('POST' if data is not None else 'GET')
  expect=expect if expect is not None else {'POST':201,'PUT':204,'PATCH':204,'DELETE':204,'OPTIONS':204}.get(method,200)
  url=BASE[site]+'/api/'+path
  headers={'Cookie':'; '.join(f'{k}={v}' for k,v in self.cookies.items()),'Origin':origin or BASE[site]}
  payload=None
  if data is not None:
   headers['Content-Type']='application/json'
   payload=json.dumps(data,ensure_ascii=False).encode()
  request=u.Request(url,data=payload,headers=headers,method=method)
  try:r=u.build_opener(u.ProxyHandler({}),NoRedirect()).open(request,timeout=10)
  except urllib.error.HTTPError as e:r=e
  with r:
   self.headers=r.headers
   for h in r.headers.get_all('Set-Cookie',[]):
    c=http.cookies.SimpleCookie(h)
    for k,v in c.items():self.cookies[k]=v.value
   body=r.read().decode()
   assert r.status==expect,(site,method,path,r.status,body)
   if expect==204:
    assert body=='',body
    return None
   return json.loads(body) if body.startswith(('{','[')) else body
 def login(self,name,site='platform',password='demo123'):
  self.call(site,'session',{'username':name,'password':password})
  cfg=self.call(site,'session')
  assert cfg['user']==name and 'phone' not in cfg,cfg
 def register(self,site,name,phone,password,expect=201,**extra):
  return self.call(site,'accounts',{'username':name,'password':password,'phone':phone,**extra},expect)
 def deliver(self,slot,via='platform',expect=201):
  response=self.call(via,'ad-deliveries',{'site':slot},expect)
  if expect==201:
   assert self.headers.get('Location')=='/api/ad-deliveries/'+response['delivery']
  return response
 def report(self,delivery,kind,via='platform'):
  resource='impression' if kind=='view' else 'click'
  return self.call(via,f'ad-deliveries/{delivery}/{resource}',method='PUT')
checks=[]
def check(name,fn):
 fn();checks.append(name);print('PASS',name,flush=True)
admin=Client();anon=Client();user=Client();merchant=Client();publisher=Client()
def pages():
 for s,base in BASE.items():
  assert u.build_opener(u.ProxyHandler({})).open(base,timeout=5).status==200
  assert anon.call(s,'session')['site']==s
  assert len(anon.call(s,CATALOG[s]))>=3
check('four pages, JSON API and separate databases',pages)
def rest_contract():
 anon.call('platform','ad-deliveries',expect=405)
 assert 'POST' in anon.headers['Allow'] and 'GET' not in anon.headers['Allow']
 anon.call('platform','ad-deliveries',method='OPTIONS',origin=BASE['news'])
 assert anon.headers['Access-Control-Allow-Origin']==BASE['news']
 assert 'POST' in anon.headers['Access-Control-Allow-Methods']
 anon.call('platform','ad?site=news',expect=404)
check('HTTP methods, CORS preflight and removed action route',rest_contract)
check('admin login',lambda:admin.login('admin'))
check('incorrect password rejected',lambda:Client().call('platform','session',{'username':'admin','password':'wrong'},403))
check('anonymous administration rejected',lambda:anon.call('platform','members',expect=403))
def match():
 anon.call('platform','browsing-events',{'product':1,'category':'数码'})
 for s in ['news','feed']:assert str(anon.deliver(s)['product'])=='1'
 anon.call('platform','browsing-events',{'product':2,'category':'运动'})
 assert str(anon.deliver('news')['product'])=='2'
check('anonymous browse -> two media -> interest change',match)
def test_number():
 return f'199{randbelow(100_000_000):08d}'
def authflow():
 person_phone=test_number()
 token=uuid.uuid4().hex[:8]
 accounts={s:(s+'-'+token,'password-'+s) for s in BASE}
 for site,(name,password) in accounts.items():
  user.register(site,name,('+86 ' if site=='news' else '')+person_phone,password)
  assert user.call(site,'session')['user']==''
 user.login(accounts['shop'][0],'shop',accounts['shop'][1])
 for site in ['platform','news','feed']:
  assert user.call(site,'session')['user']=='',site
 user.call('news','session',{'username':accounts['shop'][0],'password':accounts['shop'][1]},403)
 user.call('shop','browsing-events',{'product':3,'category':'食品'})
 for site in ['platform','news','feed']:
  name,password=accounts[site]
  user.login(name,site,password)
 ad=user.deliver('news')
 assert str(ad['product'])=='3' and ad['reason']=='最近浏览商品',ad
 user.cookies.pop('AD_PLATFORM',None)
 for site in ['news','feed']:
  ad=user.deliver(site,via=site)
  assert str(ad['product'])=='3' and ad['reason']=='最近浏览商品',ad
 assert all(person_phone not in profile['who'] for profile in admin.call('platform','profiles'))
check('four independent registrations and logins; different usernames and same phone match across sites',authflow)
def registration_rules():
 client=Client()
 phone=test_number()
 token=uuid.uuid4().hex[:8]
 for site in BASE:
  name='registration-'+token
  client.call(site,'accounts',{'username':name,'password':'password123'},400)
  client.register(site,name,'12345','password123',400)
  client.register(site,name,phone,'password123',role='admin')
  client.register(site,name+'-other','+86 '+phone,'password123',409)
  client.register(site,name,test_number(),'password123',409)
  client.login(name,site,'password123')
  assert client.call(site,'session')['role']=='user'
 client.call('platform','members',expect=403)
check('phone required, normalized and unique per site; username unique; registration cannot grant admin',registration_rules)
def billing():
 delivery=anon.deliver('news')['delivery']
 anon.report(delivery,'view');anon.report(delivery,'view')
 anon.report(delivery,'click');before=admin.call('platform','stats');anon.report(delivery,'click')
 assert before==admin.call('platform','stats')
 receipt=anon.call('platform',f'ad-deliveries/{delivery}')
 assert receipt['seen']==receipt['clicked']==1,(receipt,delivery)
check('exposure and click deduplication',billing)
def submit():
 merchant.login('merchant','shop');merchant.login('merchant','platform');title='联调测试-'+uuid.uuid4().hex[:8]
 merchant.call('shop','ads',{'title':title,'category':'测试','product':'999','landing':BASE['shop']+'/?product=1','budget':11})
 ads=merchant.call('platform','ads');ad=next(x for x in ads if x['title']==title);aid=ad['id']
 anon.call('platform','browsing-events',{'product':'999','category':'测试'});assert anon.deliver('news')['id']!=aid
 admin.call('platform',f'ads/{aid}/approval',{'approved':1,'reason':'联调通过'},method='PUT');chosen=anon.deliver('news');assert chosen['id']==aid
 merchant.call('platform',f'ads/{aid}/status',{'active':0},method='PUT');assert anon.deliver('news')['id']!=aid
 merchant.call('platform',f'ads/{aid}/status',{'active':1},method='PUT')
 for typ in ['view','click']:anon.report(chosen['delivery'],typ)
 assert anon.deliver('news')['id']!=aid
 assert next(x for x in merchant.call('platform','ads') if x['id']==aid)['spent']==11
check('shop submits -> admin reviews -> pause/resume -> budget exhausted',submit)
def product_resource():
 product=merchant.call('shop','products',{'title':'REST test product','category':'家居','body':'fixture','price':'12.50'})
 path=f"products/{product['id']}"
 assert merchant.headers['Location']=='/api/'+path
 try:
  anon.call('shop',path,{'title':'blocked'},403,method='PATCH')
  merchant.call('shop',path,{'price':'18.90'},method='PATCH')
  saved=anon.call('shop',path)
  assert saved['title']=='REST test product' and saved['price_cents']==1890 and saved['body']=='fixture',saved
 finally:
  merchant.call('shop',path,method='DELETE')
  merchant.call('shop',path,method='DELETE')
 anon.call('shop',path,expect=404)
check('product resource creation, partial update and deletion',product_resource)
def slots():
 publisher.login('news');publisher.call('platform','slots/feed',{'name':'新闻推荐位','active':0},403,method='PUT')
 publisher.call('platform','slots/news',{'name':'新闻推荐位','active':0},method='PUT')
 assert anon.deliver('news',expect=204) is None
 assert anon.deliver('feed')['delivery']
 publisher.call('platform','slots/news',{'name':'新闻推荐位','active':1},method='PUT')
check('publisher isolation and slot enable/disable',slots)
def account_isolation():
 a,b=Client(),Client()
 name='same-name-'+uuid.uuid4().hex[:8]
 a.register('shop',name,test_number(),'password-shop')
 b.register('news',name,test_number(),'password-news')
 a.login(name,'shop','password-shop')
 b.login(name,'news','password-news')
 a.call('shop','browsing-events',{'product':1,'category':'数码'})
 assert b.deliver('news',via='news')['reason']=='通用广告'
 a.login('news-user1','news');a.login('feed-user1','feed')
 a.call('news','session',method='DELETE')
 assert a.call('news','session')['user']==''
 assert a.call('shop','session')['user']==name
 assert a.call('feed','session')['user']=='feed-user1'
 a.deliver('news',via='news',expect=403)
 assert a.call('platform','ad-deliveries?anonymous=1',{'site':'news'})['reason']=='通用广告'
check('same username with different phones stays isolated; logout affects only the current site',account_isolation)
def trusted_identity():
 client=Client()
 token=uuid.uuid4().hex[:8]
 own_phone,other_phone=test_number(),test_number()
 client.register('shop','buyer-'+token,own_phone,'password-shop')
 client.register('news','reader-'+token,own_phone,'password-news')
 client.register('news','other-'+token,other_phone,'password-news')
 client.login('buyer-'+token,'shop','password-shop')
 client.call('shop','browsing-events',{'product':1,'category':'数码','phone':other_phone})
 client.login('reader-'+token,'news','password-news')
 ad=client.deliver('news',via='news')
 assert str(ad['product'])=='1' and ad['reason']=='最近浏览商品'
 client.login('other-'+token,'news','password-news')
 assert client.deliver('news',via='news')['reason']=='通用广告'
 client.call('shop','ads',{},403)
 client.call('platform','authorize?target='+p.quote(BASE['news']),expect=404)
 client.call('news','callback?code=unused',expect=404)
check('relayed identity comes from the local session; old login exchange is disabled',trusted_identity)
def concurrent_billing():
 c=Client();c.login('merchant');tag=uuid.uuid4().hex[:12]
 c.call('platform','ads',{'title':'Concurrent-'+tag,'category':tag,'product':tag,'landing':BASE['shop']+'/?product=1','budget':11})
 ad=next(a for a in c.call('platform','ads') if a['title']=='Concurrent-'+tag)
 admin.call('platform',f"ads/{ad['id']}/approval",{'approved':1,'reason':'test'},method='PUT')
 guest=Client();guest.call('platform','browsing-events',{'product':tag,'category':tag})
 deliveries=[guest.deliver('news')['delivery'] for _ in range(6)]
 def send(pair):
  visitor=Client();visitor.cookies=guest.cookies.copy()
  return visitor.report(*pair)
 with ThreadPoolExecutor(max_workers=6) as pool:list(pool.map(send,[(d,t) for d in deliveries for t in ['view','click','view','click']]))
 # Lock acquisition order is not fixed. A click costs 10 cents; if at
 # least two views are charged first, none of the clicks fits the remaining
 # budget. All six views then cost 6 cents. Otherwise one click and one
 # view exhaust the 11-cent budget. Neither outcome is an overcharge.
 spent=next(a for a in c.call('platform','ads') if a['id']==ad['id'])['spent']
 assert spent in (6,11),spent
 rows=[r for r in admin.call('platform','stats') if r['title']==ad['title']]
 assert sum(r['cents'] for r in rows)==spent
 assert sum(r['impressions'] for r in rows)==6 and sum(r['clicks'] for r in rows)==6
 # With enough budget, concurrent duplicate reports for one delivery must
 # always produce exactly one view charge and one click charge.
 c.call('platform','ads',{'title':'Duplicate-'+tag,'category':tag,'product':tag,'landing':BASE['shop']+'/','budget':100})
 full=next(a for a in c.call('platform','ads') if a['title']=='Duplicate-'+tag)
 admin.call('platform',f"ads/{full['id']}/approval",{'approved':1,'reason':'test'},method='PUT')
 c.call('platform',f"ads/{ad['id']}/status",{'active':0},method='PUT')
 delivery=guest.deliver('news')['delivery']
 with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(send,[(delivery,t) for _ in range(8) for t in ['view','click']]))
 assert next(a for a in c.call('platform','ads') if a['id']==full['id'])['spent']==11
 rows=[r for r in admin.call('platform','stats') if r['title']==full['title']]
 assert sum(r['cents'] for r in rows)==11
 assert sum(r['impressions'] for r in rows)==1 and sum(r['clicks'] for r in rows)==1
 c.call('platform',f"ads/{full['id']}/status",{'active':0},method='PUT')
check('parallel delivery events never overcharge and stay deduplicated',concurrent_billing)
def category_tie():
 c=Client();c.login('merchant');tag=uuid.uuid4().hex[:12]
 categories=[tag+'A',tag+'B']
 ids=[]
 for cat in categories:
  c.call('platform','ads',{'title':cat,'category':cat,'product':cat,'landing':BASE['shop']+'/','budget':100})
  aid=next(x['id'] for x in c.call('platform','ads') if x['title']==cat);ids.append(aid)
  admin.call('platform',f'ads/{aid}/approval',{'approved':1,'reason':'test'},method='PUT')
 guest=Client()
 for cat in categories:guest.call('platform','browsing-events',{'product':'no-exact-product','category':cat})
 assert all(guest.deliver('news')['category']==categories[-1] for _ in range(6))
 for aid in ids:c.call('platform',f'ads/{aid}/status',{'active':0},method='PUT')
check('equal category scores prefer the most recently viewed category',category_tie)
def fee_totals():
 assert sum(x['spent'] for x in admin.call('platform','ads'))==sum(x['cents'] for x in admin.call('platform','stats'))
check('advertiser spend equals publisher revenue',fee_totals)
print(json.dumps({'passed':len(checks),'checks':checks},ensure_ascii=False,indent=2))
