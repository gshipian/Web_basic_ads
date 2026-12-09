"""HTTP integration checks against four real Tomcat instances and isolated MySQL.
The HTTP client stores server cookies; this does not test browser cookie policy.
"""
import urllib.request as u, urllib.parse as p, urllib.error, json, http.cookies, uuid
import os
from concurrent.futures import ThreadPoolExecutor
BASE_PORT=int(os.environ.get('AD_TEST_BASE_PORT','19100'))
BASE={s:f'http://127.0.0.1:{BASE_PORT+i}' for i,s in enumerate(['shop','platform','news','feed'])}
class NoRedirect(u.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
class Client:
 def __init__(self):self.cookies={}
 def call(self,site,path,data=None,expect=200):
  url=BASE[site]+'/api/'+path
  request=u.Request(url,data=p.urlencode(data).encode() if data is not None else None,headers={'Cookie':'; '.join(f'{k}={v}' for k,v in self.cookies.items()),'Origin':BASE[site]})
  try:r=u.build_opener(u.ProxyHandler({}),NoRedirect()).open(request,timeout=10)
  except urllib.error.HTTPError as e:r=e
  for h in r.headers.get_all('Set-Cookie',[]):
   c=http.cookies.SimpleCookie(h)
   for k,v in c.items():self.cookies[k]=v.value
  body=r.read().decode();assert r.status==expect,(site,path,r.status,body)
  return json.loads(body) if body.startswith(('{','[')) else body
 def login(self,name,site='platform'):
  self.call('platform','config');self.call('platform','login',{'username':name,'password':'demo123'})
  if site!='platform':
   self.call(site,'config');link=self.call('platform','authorize?'+p.urlencode({'target':BASE[site]}))['url'];self.call(site,'callback?'+p.urlsplit(link).query,expect=302)
   assert self.call(site,'config')['user']==name
checks=[]
def check(name,fn):
 fn();checks.append(name);print('PASS',name,flush=True)
admin=Client();anon=Client();user=Client();merchant=Client();publisher=Client()
def pages():
 for s,base in BASE.items():
  assert u.build_opener(u.ProxyHandler({})).open(base,timeout=5).status==200
  assert anon.call(s,'config')['site']==s
  assert len(anon.call(s,'content'))>=3
check('four pages, JSON API and separate databases',pages)
check('admin login',lambda:admin.login('admin'))
check('incorrect password rejected',lambda:Client().call('platform','login',{'username':'admin','password':'wrong'},403))
check('anonymous administration rejected',lambda:anon.call('platform','members',expect=403))
def match():
 anon.call('platform','browse',{'product':1,'category':'数码'})
 for s in ['news','feed']:assert str(anon.call('platform','ad?site='+s)['product'])=='1'
 anon.call('platform','browse',{'product':2,'category':'运动'})
 assert str(anon.call('platform','ad?site=news')['product'])=='2'
check('anonymous browse -> two media -> interest change',match)
def authflow():
 user.login('user1','shop');user.login('user1','news');user.login('user1','feed')
 user.cookies.pop('AD_PLATFORM',None);user.cookies.pop('visitor',None)
 user.call('shop','relay',{'action':'browse','product':3,'category':'食品'})
 for s in ['news','feed']:assert str(user.call(s,'relay',{'action':'ad','site':s})['product'])=='3'
check('one-time login exchange; local sessions work without platform cookie',authflow)
def billing():
 ad=anon.call('platform','ad?site=news');params={'id':ad['delivery'],'type':'view'}
 anon.call('platform','event',params);anon.call('platform','event',params)
 params['type']='click';anon.call('platform','event',params);before=admin.call('platform','stats');anon.call('platform','event',params);assert before==admin.call('platform','stats')
check('exposure and click deduplication',billing)
def submit():
 merchant.login('merchant','shop');title='联调测试-'+uuid.uuid4().hex[:8]
 merchant.call('shop','relay',{'action':'submit','title':title,'category':'测试','product':'999','landing':BASE['shop']+'/?product=1','budget':11})
 ads=merchant.call('platform','ads');ad=next(x for x in ads if x['title']==title);aid=ad['id']
 anon.call('platform','browse',{'product':'999','category':'测试'});assert anon.call('platform','ad?site=news')['id']!=aid
 admin.call('platform','review',{'id':aid,'approved':1,'reason':'联调通过'});chosen=anon.call('platform','ad?site=news');assert chosen['id']==aid
 merchant.call('platform','toggle',{'id':aid,'active':0});assert anon.call('platform','ad?site=news')['id']!=aid
 merchant.call('platform','toggle',{'id':aid,'active':1})
 for typ in ['view','click']:anon.call('platform','event',{'id':chosen['delivery'],'type':typ})
 assert anon.call('platform','ad?site=news')['id']!=aid
 assert next(x for x in merchant.call('platform','ads') if x['id']==aid)['spent']==11
check('shop submits -> admin reviews -> pause/resume -> budget exhausted',submit)
def slots():
 publisher.login('news');publisher.call('platform','slot-save',{'site':'feed','name':'新闻推荐位','active':0})
 assert anon.call('platform','ad?site=news').get('empty')
 assert not anon.call('platform','ad?site=feed').get('empty')
 publisher.call('platform','slot-save',{'name':'新闻推荐位','active':1})
check('publisher isolation and slot enable/disable',slots)
def account_isolation():
 a,b=Client(),Client()
 a.login('user1','shop');a.login('user1','news')
 b.login('user2','shop');b.login('user2','feed')
 a.call('shop','relay',{'action':'browse','product':1,'category':'数码'})
 b.call('shop','relay',{'action':'browse','product':2,'category':'运动'})
 assert str(a.call('news','relay',{'action':'ad','site':'news'})['product'])=='1'
 assert str(b.call('feed','relay',{'action':'ad','site':'feed'})['product'])=='2'
 # Platform still knows user1, but the media explicitly switched to anonymous.
 a.call('news','logout',{})
 assert a.call('news','config')['user']==''
 a.call('news','relay',{'action':'ad','site':'news'},403)
 guest=a.call('platform','ad?site=news&anonymous=1')
 assert guest['reason']=='通用广告',guest
check('account separation and anonymous identity after local logout',account_isolation)
def code_replay():
 c=Client();c.login('user2');c.call('news','config')
 link=c.call('platform','authorize?'+p.urlencode({'target':BASE['news']}))['url']
 callback='callback?'+p.urlsplit(link).query
 c.call('news',callback,expect=302)
 c.call('news',callback,expect=403)
 c.call('platform','authorize?target=http%3A%2F%2Fexample.invalid',expect=403)
check('login code replay and unregistered callback rejected',code_replay)
def concurrent_billing():
 c=Client();c.login('merchant');tag=uuid.uuid4().hex[:12]
 c.call('platform','submit',{'title':'Concurrent-'+tag,'category':tag,'product':tag,'landing':BASE['shop']+'/?product=1','budget':11})
 ad=next(a for a in c.call('platform','ads') if a['title']=='Concurrent-'+tag)
 admin.call('platform','review',{'id':ad['id'],'approved':1,'reason':'test'})
 guest=Client();guest.call('platform','browse',{'product':tag,'category':tag})
 deliveries=[guest.call('platform','ad?site=news')['delivery'] for _ in range(6)]
 def send(pair):
  visitor=Client();visitor.cookies=guest.cookies.copy()
  return visitor.call('platform','event',{'id':pair[0],'type':pair[1]})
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
 c.call('platform','submit',{'title':'Duplicate-'+tag,'category':tag,'product':tag,'landing':BASE['shop']+'/','budget':100})
 full=next(a for a in c.call('platform','ads') if a['title']=='Duplicate-'+tag)
 admin.call('platform','review',{'id':full['id'],'approved':1,'reason':'test'})
 c.call('platform','toggle',{'id':ad['id'],'active':0})
 delivery=guest.call('platform','ad?site=news')['delivery']
 with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(send,[(delivery,t) for _ in range(8) for t in ['view','click']]))
 assert next(a for a in c.call('platform','ads') if a['id']==full['id'])['spent']==11
 rows=[r for r in admin.call('platform','stats') if r['title']==full['title']]
 assert sum(r['cents'] for r in rows)==11
 assert sum(r['impressions'] for r in rows)==1 and sum(r['clicks'] for r in rows)==1
 c.call('platform','toggle',{'id':full['id'],'active':0})
check('parallel delivery events never overcharge and stay deduplicated',concurrent_billing)
def category_tie():
 c=Client();c.login('merchant');tag=uuid.uuid4().hex[:12]
 categories=[tag+'A',tag+'B']
 ids=[]
 for cat in categories:
  c.call('platform','submit',{'title':cat,'category':cat,'product':cat,'landing':BASE['shop']+'/','budget':100})
  aid=next(x['id'] for x in c.call('platform','ads') if x['title']==cat);ids.append(aid)
  admin.call('platform','review',{'id':aid,'approved':1,'reason':'test'})
 guest=Client()
 for cat in categories:guest.call('platform','browse',{'product':'no-exact-product','category':cat})
 assert all(guest.call('platform','ad?site=news')['category']==categories[-1] for _ in range(6))
 for aid in ids:c.call('platform','toggle',{'id':aid,'active':0})
check('equal category scores prefer the most recently viewed category',category_tie)
def fee_totals():
 assert sum(x['spent'] for x in admin.call('platform','ads'))==sum(x['cents'] for x in admin.call('platform','stats'))
check('advertiser spend equals publisher revenue',fee_totals)
print(json.dumps({'passed':len(checks),'checks':checks},ensure_ascii=False,indent=2))
