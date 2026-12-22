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
 def deliver(self,slot,via=None,expect=201):
  response=self.call(via or slot,'ad-deliveries',{'site':slot},expect)
  if expect==201:
   assert self.headers.get('Location')=='/api/ad-deliveries/'+response['delivery']
  return response
 def report(self,delivery,kind,via='news',expect=204):
  resource='impression' if kind=='view' else 'click'
  return self.call(via,f'ad-deliveries/{delivery}/{resource}',expect=expect,method='PUT')
checks=[]
def check(name,fn):
 fn();checks.append(name);print('PASS',name,flush=True)
admin=Client();anon=Client();user=Client();merchant=Client();publisher=Client();reader=Client()
def pages():
 for s,base in BASE.items():
  assert u.build_opener(u.ProxyHandler({})).open(base,timeout=5).status==200
  assert anon.call(s,'session')['site']==s
  if s=='platform':
   anon.call(s,CATALOG[s],expect=403)
  else:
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
def general_ads():
 from collections import Counter
 fresh=Client()
 for site in ('news','feed'):
  counts=Counter(fresh.deliver(site)['category'] for _ in range(100))
  assert len(counts)==3 and min(counts.values())>0,counts
  print('GUEST_RANDOM',site,dict(counts),flush=True)
  token=fresh.deliver(site)['delivery']
  other=Client();other.deliver(site)
  other.report(token,'view',via=site,expect=404)
  fresh.call(site,'ad-deliveries/'+token,expect=403)
  fresh.report(token,'view',via=site)
  fresh.report(token,'view',via=site)
  assert fresh.call(site,'session')['user']==''
  fresh.call(site,'ui-events',{'type':'view','target':'home'},403)
 assert not admin.call('platform','profiles')
check('anonymous random ads on both media; session isolation; no interest profile',general_ads)
def signed_general_ads():
 from collections import Counter
 fresh=Client();tag=uuid.uuid4().hex[:8]
 for site in ('news','feed'):
  fresh.register(site,'general-'+tag,'199'+str(randbelow(100_000_000)).zfill(8),'password123')
  fresh.login('general-'+tag,site,'password123')
  counts=Counter()
  for _ in range(100):
   ad=fresh.deliver(site)
   assert ad['reason']=='通用广告'
   counts[ad['category']]+=1
  assert len(counts)==3,counts
  print('LOGIN_RANDOM',site,dict(counts),flush=True)
check('signed-in users without interests receive all three generic ad categories',signed_general_ads)
check('incorrect password rejected',lambda:Client().call('platform','session',{'username':'admin','password':'wrong'},403))
check('anonymous administration rejected',lambda:anon.call('platform','members',expect=403))
def guest_permissions():
 for site,catalog in CATALOG.items():
  anon.call(site,'ui-events',{'type':'view','target':'home'},403)
  if site=='platform':
   for path in ('content/1','ads','ads/1','members','profiles','slots','stats'):
    anon.call(site,path,expect=403)
  else:
   anon.call(site,catalog+'?manage=1',expect=403)
   anon.call(site,catalog+'/1?manage=1',expect=403)
   anon.call(site,catalog,{'title':'Denied','category':'数码'},403)
   anon.call(site,catalog+'/1',{'title':'Denied'},403,method='PATCH')
   anon.call(site,catalog+'/1',expect=403,method='DELETE')
 for site in ('shop','platform'):
  anon.call(site,'browsing-events',{'product':1,'category':'数码'},403)
  anon.call(site,'ads',{},403)
 anon.deliver('news',via='platform',expect=403)
 for site in ('news','feed'):
  ad=anon.deliver(site,via=site)
  assert ad['reason']=='通用广告'
  anon.call(site,'ad-deliveries/'+ad['delivery'],expect=403)
  Client().report(ad['delivery'],'view',via=site,expect=403)
  anon.report(ad['delivery'],'view',via=site)
  anon.report(ad['delivery'],'view',via=site)
check('guests see only published storefront/media content and no platform business data',guest_permissions)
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
 user.deliver('news',via='platform',expect=403)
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
  if site=='shop':
   client.register(site,name,phone,'password123',400,role='admin',confirmPassword='password123')
   client.register(site,name,phone,'password123')
  else:
   client.register(site,name,phone,'password123',role='admin')
  client.register(site,name+'-other','+86 '+phone,'password123',409)
  client.register(site,name,test_number(),'password123',409)
  client.login(name,site,'password123')
  assert client.call(site,'session')['role']=='user'
 client.call('platform','members',expect=403)
check('phone required, normalized and unique per site; username unique; registration cannot grant admin',registration_rules)
def billing():
 reader.login('user1','shop');reader.login('news-user1','news');reader.login('feed-user1','feed')
 reader.call('shop','browsing-events',{'product':1})
 creative=reader.deliver('news')
 assert set(creative)=={'id','title','category','product','landing','delivery','reason'},creative
 delivery=creative['delivery']
 reader.report(delivery,'view');reader.report(delivery,'view')
 reader.report(delivery,'click');before=admin.call('platform','stats');reader.report(delivery,'click')
 assert before==admin.call('platform','stats')
 receipt=reader.call('news',f'ad-deliveries/{delivery}')
 assert receipt['seen']==receipt['clicked']==1,(receipt,delivery)
 other=Client()
 other.login('news-user2','news')
 other.call('news',f'ad-deliveries/{delivery}',expect=404)
 other.report(delivery,'click',expect=404)
 reader.call('feed',f'ad-deliveries/{delivery}',expect=404)
 reader.report(delivery,'click',via='feed',expect=404)
 anon.call('news',f'ad-deliveries/{delivery}',expect=403)
 reader.call('platform',f'ad-deliveries/{delivery}',expect=403)
 admin.report(delivery,'click',via='platform',expect=403)
 assert before==admin.call('platform','stats')
check('exposure and click deduplication',billing)
def submit():
 merchant.login('merchant','shop');merchant.login('merchant','platform');title='联调测试-'+uuid.uuid4().hex[:8]
 product=merchant.call('shop','products',{'title':title,'category':'测试'})['id']
 merchant.call('shop','ads',{'title':title,'product':product,'budget':11})
 ads=merchant.call('platform','ads');ad=next(x for x in ads if x['title']==title);aid=ad['id']
 reader.call('shop','browsing-events',{'product':product});assert reader.deliver('news')['id']!=aid
 admin.call('platform',f'ads/{aid}/approval',{'approved':1,'reason':'联调通过'},method='PUT');chosen=reader.deliver('news');assert chosen['id']==aid
 assert reader.deliver('feed')['id']==aid
 merchant.call('platform',f'ads/{aid}/status',{'active':0},method='PUT');assert reader.deliver('news')['id']!=aid
 merchant.call('platform',f'ads/{aid}/status',{'active':1},method='PUT')
 for typ in ['view','click']:reader.report(chosen['delivery'],typ)
 assert reader.deliver('news')['id']!=aid
 assert next(x for x in merchant.call('platform','ads') if x['id']==aid)['spent']==11
check('shop submits -> admin reviews -> pause/resume -> budget exhausted',submit)
def eligibility():
 title='Eligibility-'+uuid.uuid4().hex[:8]
 product=merchant.call('shop','products',{'title':title,'category':'Furniture','price':'88.50'})['id']
 assert anon.call('shop',f'products/{product}')['price_cents']==8850
 merchant.call('shop','ads',{'title':title,'product':product,'budget':500})
 aid=next(x['id'] for x in merchant.call('platform','ads') if x['title']==title)
 reader.call('shop','browsing-events',{'product':product})
 def verify(expected):
  for site in ('news','feed'):
   ad=reader.deliver(site)
   assert (ad['id']==aid)==expected,(site,ad,expected)
 def review(status):
  admin.call('platform',f'ads/{aid}/approval',{'approved':status},method='PUT')
 verify(False);review(-1);verify(False);review(1);verify(True)
 for dates in ({'starts':'2029-01-01 00:00:00','ends':'2030-01-01 00:00:00'},{'starts':'2020-01-01 00:00:00','ends':'2021-01-01 00:00:00'},{'starts':'2020-01-01 00:00:00','ends':'2030-01-01 00:00:00'}):
  merchant.call('platform',f'ads/{aid}',dates,method='PATCH')
  review(1);verify(dates['ends']=='2030-01-01 00:00:00' and dates['starts']=='2020-01-01 00:00:00')
 merchant.call('platform',f'ads/{aid}/status',{'active':0},method='PUT');verify(False)
 merchant.call('platform',f'ads/{aid}/status',{'active':1},method='PUT');verify(True)
 merchant.call('platform',f'ads/{aid}/status',{'active':0},method='PUT')
check('new category, rejection, schedule, pause and resume on both media',eligibility)
def product_resource():
 product=merchant.call('shop','products',{'title':'REST test product','category':'家居','body':'fixture','price':'12.50'})
 path=f"products/{product['id']}"
 assert merchant.headers['Location']=='/api/'+path
 try:
  anon.call('shop',path,{'title':'blocked'},403,method='PATCH')
  merchant.call('shop',path,{'price':'18.90'},method='PATCH')
  saved=anon.call('shop',path)
  assert saved['title']=='REST test product' and saved['price_cents']==1890 and saved['body']=='fixture',saved
  merchant.call('shop',path,{'active':0},method='PATCH')
  anon.call('shop',path,expect=404)
  assert all(row['id']!=product['id'] for row in anon.call('shop','products'))
  assert merchant.call('shop',path+'?manage=1')['active']==0
 finally:
  merchant.call('shop',path,method='DELETE')
  merchant.call('shop',path,expect=404,method='DELETE')
 anon.call('shop',path,expect=404)
check('product resource creation, partial update and deletion',product_resource)
if os.environ.get('AD_TEST_SECOND_SHOP_MERCHANT'):
 def shop_product_ownership():
  other=Client()
  other.login(os.environ['AD_TEST_SECOND_SHOP_MERCHANT'],'shop')
  phone=os.environ.get('AD_TEST_SECOND_SHOP_MERCHANT_PHONE')
  if phone:
   admin.call('platform','members',{'username':'unlinked-'+uuid.uuid4().hex[:8],
       'phone':phone,'password':'password123','role':'merchant'})
   own=other.call('shop','products',{'title':'Unlinked advertiser test','category':'家居'})['id']
   try:
    other.call('shop','ads',{'title':'Denied','product':own,'budget':100},403)
   finally:
    other.call('shop',f'products/{own}',method='DELETE')
  item=merchant.call('shop','products',{'title':'Shop ownership test','category':'家居'})['id']
  path=f'products/{item}'
  try:
   assert other.call('shop',path)['id']==item
   assert all(row['id']!=item for row in other.call('shop','products?manage=1'))
   other.call('shop',path+'?manage=1',expect=404)
   other.call('shop',path,{'title':'Denied'},404,method='PATCH')
   other.call('shop',path,expect=404,method='DELETE')
   other.call('shop','ads',{'title':'Denied','product':item,'budget':100},404)
   merchant.call('shop',path,{'active':0},method='PATCH')
   other.call('shop',path,expect=404)
   assert merchant.call('shop',path+'?manage=1')['id']==item
  finally:
   merchant.call('shop',path,method='DELETE')
 check('shop product ownership and explicit links for cross-site ad submissions',shop_product_ownership)
def slots():
 publisher.login('news');publisher.call('platform','slots/feed',{'name':'新闻推荐位','active':0},403,method='PUT')
 publisher.call('platform','slots/news',{'name':'新闻推荐位','active':0},method='PUT')
 assert reader.deliver('news',expect=204) is None
 assert reader.deliver('feed')['delivery']
 publisher.call('platform','slots/news',{'name':'新闻推荐位','active':1},method='PUT')
check('publisher isolation and slot enable/disable',slots)
def media_management_visibility():
 for site in ('news','feed'):
  editor=Client()
  editor.login(site,site)
  catalog=CATALOG[site]
  item=editor.call(site,catalog,{'title':'Moderation test','category':'数码'})['id']
  path=f'{catalog}/{item}'
  try:
   assert anon.call(site,path)['id']==item
   editor.call(site,path,{'active':0},method='PATCH')
   anon.call(site,path,expect=404)
   reader.call(site,path,expect=404)
   reader.call(site,catalog+'?manage=1',expect=403)
   reader.call(site,path,{'active':1},403,method='PATCH')
   reader.call(site,path,expect=403,method='DELETE')
   assert all(row['id']!=item for row in reader.call(site,catalog))
   assert editor.call(site,path+'?manage=1')['active']==0
  finally:
   editor.call(site,path,method='DELETE')
check('only the designated media publisher can read and edit unpublished posts',media_management_visibility)

def platform_ownership():
 other=Client()
 name='merchant-'+uuid.uuid4().hex[:8]
 admin.call('platform','members',{'username':name,'phone':test_number(),'password':'password123','role':'merchant'})
 other.login(name,password='password123')
 assert not other.call('platform','ads')
 assert not other.call('platform','stats')
 target=merchant.call('platform','ads')[0]
 path=f"ads/{target['id']}"
 other.call('platform',path,expect=404)
 other.call('platform',path,{'title':'Denied'},404,method='PATCH')
 other.call('platform',path+'/status',{'active':0},404,method='PUT')
 other.call('platform',path+'/approval',{'approved':1},403,method='PUT')
 other.call('platform','members',expect=403)
 other.call('platform','profiles',expect=403)
 user.call('platform','ads',{},403)
 assert merchant.call('platform',path)==target
 other.call('platform','ui-events',{'type':'view','target':'home'},204)
 admin.call('platform','members?username='+p.quote(name),{'enabled':0},method='PATCH')
 other.call('platform','ui-events',{'type':'view','target':'home'},403)
 other.call('platform','ads',expect=403)
 assert other.call('platform','session')['user']==''
check('advertiser ownership, administrator rights and disabled sessions',platform_ownership)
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
 assert a.deliver('news',via='news')['reason']=='通用广告'
 a.call('platform','ad-deliveries?anonymous=1',{'site':'news'},403)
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
 product=merchant.call('shop','products',{'title':tag,'category':tag})['id']
 c.call('platform','ads',{'title':'Concurrent-'+tag,'category':tag,'product':product,'landing':BASE['shop']+'/?product=1','budget':11})
 ad=next(a for a in c.call('platform','ads') if a['title']=='Concurrent-'+tag)
 admin.call('platform',f"ads/{ad['id']}/approval",{'approved':1,'reason':'test'},method='PUT')
 reader.call('shop','browsing-events',{'product':product})
 deliveries=[reader.deliver('news')['delivery'] for _ in range(6)]
 def send(pair):
  visitor=Client();visitor.cookies=reader.cookies.copy()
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
 c.call('platform','ads',{'title':'Duplicate-'+tag,'category':tag,'product':product,'landing':BASE['shop']+'/','budget':100})
 full=next(a for a in c.call('platform','ads') if a['title']=='Duplicate-'+tag)
 admin.call('platform',f"ads/{full['id']}/approval",{'approved':1,'reason':'test'},method='PUT')
 c.call('platform',f"ads/{ad['id']}/status",{'active':0},method='PUT')
 delivery=reader.deliver('news')['delivery']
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
 visitor=Client()
 visitor.login('user2','shop')
 visitor.login('news-user2','news')
 for cat in categories:
  product=merchant.call('shop','products',{'title':cat,'category':cat})['id']
  visitor.call('shop','browsing-events',{'product':product})
  c.call('platform','ads',{'title':cat,'category':cat,'product':cat,'landing':BASE['shop']+'/','budget':100})
  aid=next(x['id'] for x in c.call('platform','ads') if x['title']==cat);ids.append(aid)
  admin.call('platform',f'ads/{aid}/approval',{'approved':1,'reason':'test'},method='PUT')
 assert all(visitor.deliver('news')['category']==categories[-1] for _ in range(6))
 for aid in ids:c.call('platform',f'ads/{aid}/status',{'active':0},method='PUT')
check('equal category scores prefer the most recently viewed category',category_tie)
def fee_totals():
 assert sum(x['spent'] for x in admin.call('platform','ads'))==sum(x['cents'] for x in admin.call('platform','stats'))
check('advertiser spend equals publisher revenue',fee_totals)
print(json.dumps({'passed':len(checks),'checks':checks},ensure_ascii=False,indent=2))
