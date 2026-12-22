"""Real HTTP tests; run exclusively on an isolated four-site instance."""
import os, json, uuid, urllib.request as u, urllib.error, http.cookies
from concurrent.futures import ThreadPoolExecutor
from secrets import randbelow
assert os.environ.get('AD_TEST_ISOLATED')=='1', 'Use an isolated test database'
base=int(os.environ['AD_TEST_BASE_PORT'])
BASE={s:f'http://127.0.0.1:{base+i}/api/' for i,s in enumerate(('shop','platform','news','feed'))}
class Client:
 def __init__(self): self.cookies={}
 def call(self,site,path,method='GET',body=None,expect=200):
  url=BASE[site]+path
  headers={'Origin':BASE[site].split('/api/')[0],'Cookie':'; '.join(f'{k}={v}' for k,v in self.cookies.items())}
  if body is not None: headers['Content-Type']='application/json'
  req=u.Request(url,data=None if body is None else json.dumps(body,ensure_ascii=False).encode(),headers=headers,method=method)
  try:r=u.build_opener(u.ProxyHandler({})).open(req,timeout=15)
  except urllib.error.HTTPError as e:r=e
  with r:
   for h in r.headers.get_all('Set-Cookie',[]):
    c=http.cookies.SimpleCookie(h)
    for k,v in c.items(): self.cookies[k]=v.value
   data=r.read().decode()
   assert r.status==expect,(site,path,method,expect,r.status,data)
   return json.loads(data) if data else None
 def login(self,site,username,password='demo123',expect=201,**extra):
  return self.call(site,'session','POST',dict(username=username,password=password,**extra),expect)
 def register(self,username,phone,role,expect=201,**extra):
  return self.call('shop','accounts','POST',dict(username=username,phone=phone,password='test1234',confirmPassword='test1234',role=role,**extra),expect)
 def clone(self):
  c=Client();c.cookies=self.cookies.copy();return c
def number(): return '198'+str(randbelow(100_000_000)).zfill(8)
def tag(): return uuid.uuid4().hex[:10]
def passed(name): print('PASS',name,flush=True)
def product(client,title):
 return client.call('shop','products','POST',dict(title=title,category='数码',body='test',price='1.00'),201)['id']
def review(id,state):
 admin.call('shop',f'merchant-applications/{id}/approval','PUT',dict(status=state,reason='review test'),204)
def status(phone,action):
 admin.call('shop','accounts/status','PUT',dict(phone=phone,action=action),204)
def app(client):return client.call('shop','merchant-applications/me')
def submit(client,id,expect=201):
 return client.call('shop','ads','POST',dict(product=id,title='new merchant ad',budget=1000),expect)
def platform_submit(client,id,expect):
 return client.call('platform','ads','POST',dict(title='direct ad',category='数码',product=str(id),landing='http://example.test/product',budget=1000),expect)
admin=Client();admin.login('shop','shop-admin',loginMode='admin')
pa=Client();pa.login('platform','admin')
u1,m1,m2=Client(),Client(),Client()
uid,mid1,mid2='buyer-'+tag(),'merchant-'+tag(),'merchant-'+tag()
p1,p2,p3=number(),number(),number()
assert u1.register(uid,p1,'user')['application_status']=='none'
assert u1.login('shop',uid,'test1234')['role']=='user';passed('T01 ordinary registration')
assert m1.register(mid1,p2,'merchant')['application_status']=='pending';passed('T02 merchant application')
assert m1.login('shop',mid1,'test1234')['role']=='user' and app(m1)['status']=='pending';passed('T03 pending merchant has user role')
u1.call('shop','products?manage=1',expect=403);passed('T04 user cannot manage products')
u1.call('shop','accounts',expect=403);u1.call('shop','merchant-applications',expect=403);passed('T05 user cannot manage accounts')
m1.call('shop','products','POST',dict(title='bad',category='数码'),403);submit(m1,1,403);passed('T06 pending merchant forbidden')
id1=app(m1)['id'];before=m1.clone();review(id1,'approved')
assert m1.call('shop','session')['user']==''
m1.call('shop','products?manage=1',expect=403)
assert m1.login('shop',mid1,'test1234')['role']=='merchant'
assert app(m1)['status']=='approved';passed('T07 approved; previous role session invalidated')
prod1=product(m1,'first merchant product');assert any(x['id']==prod1 for x in m1.call('shop','products?manage=1'));passed('T08 merchant manages own product')
m2.register(mid2,p3,'merchant');m2.login('shop',mid2,'test1234');id2=app(m2)['id'];review(id2,'rejected')
assert app(m2)['status']=='rejected';passed('T09 rejected')
m2.call('shop','products','POST',dict(title='bad',category='数码'),403);passed('T10 rejected cannot manage')
stale=m1.clone();stale_without_probe=m1.clone();status(p2,'disable');passed('T11 disabled')
stale.call('shop','products?manage=1',expect=403)
stale.call('shop','ads','POST',dict(product=prod1,title='bad',budget=1000),403);passed('T12 stale session rejected')
status(p2,'enable');stale_without_probe.call('shop','products?manage=1',expect=403)
assert m1.login('shop',mid1,'test1234')['role']=='merchant';passed('T13 restored, old session cannot resurrect')
u1.call('shop','accounts/status','PUT',dict(phone=p1,action='enable',role='merchant'),403)
u1.call('shop',f'merchant-applications/{id1}/approval','PUT',dict(status='approved'),403)
Client().register('bad-'+tag(),number(),'admin',400);passed('T14 roles not self-assignable')
m1.call('shop','accounts/status','PUT',dict(phone=p3,action='disable'),403)
m1.call('shop','accounts?phone='+p3,'DELETE',expect=403);passed('T15 cannot change other accounts')
admin.call('platform','members',expect=403);admin.call('shop','products?manage=1',expect=403);submit(admin,1,403);passed('T16 shop admin only administers shop accounts')
Client().call('shop','accounts',expect=403);Client().call('shop','merchant-applications',expect=403);passed('T17 guest administration forbidden')
# Same phone alone is insufficient; platform admin explicitly grants its merchant role.
submit(m1,prod1,403)
pn='ad-'+tag()
pc=Client()
pc.call('platform','accounts','POST',dict(username=pn,phone=p2,password='test1234'),201)
m1.call('shop','shop-advertisers','POST',dict(username=pn,password='test1234'),403)
# A previously registered platform user must be explicitly authorized by platform admin.
pc.login('platform',pn,'test1234')
pc.call('platform','members/merchant-authorization','PUT',dict(username=pn),403)
pa.call('platform','members/merchant-authorization','PUT',dict(username=pn),204)
assert pc.call('platform','session')['user']==''
m1.call('shop','shop-advertisers','POST',dict(username=pn,password='test1234'),204)
# A second fresh platform merchant identity can be provisioned through platform admin.
m2.call('shop','merchant-applications','POST',{},201);new_id=app(m2)['id'];assert new_id!=id2
review(new_id,'approved');m2.login('shop',mid2,'test1234')
prod2=product(m2,'second merchant product')
platform_name='ad-'+tag()
pa.call('platform','members','POST',dict(username=platform_name,phone=p3,password='test1234',role='merchant'),201)
m2.call('shop','shop-advertisers','POST',dict(username=platform_name,password='wrong'),403)
m2.call('shop','shop-advertisers','POST',dict(username=platform_name,password='test1234'),204)
m2.call('shop','shop-advertisers','POST',dict(username=platform_name,password='test1234'),204)
ad=submit(m2,prod2)['id'];pc2=Client();pc2.login('platform',platform_name,'test1234')
assert any(x['id']==ad for x in pc2.call('platform','ads'));passed('T18 approved linked merchant submits ad')
# Old identities unaffected and cross-account data isolation.
assert prod2 not in [x['id'] for x in m1.call('shop','products?manage=1')]
m1.call('shop',f'products/{prod2}','PATCH',dict(title='overwrite'),404)
m1.call('shop',f'products/{prod2}','DELETE',expect=404);submit(m1,prod2,404)
m1.call('shop','shop-advertisers','POST',dict(username=platform_name,password='test1234'),403)
old=Client();old.login('platform','merchant');old.call('platform',f'ads/{ad}',expect=404)
assert not any(x['id']==ad for x in old.call('platform','ads'))
status(p3,'disable');submit(m2,prod2,403);platform_submit(pc2,prod2,403)
# Existing ad preserved, platform admin can still approve it.
pa.call('platform',f'ads/{ad}/approval','PUT',dict(approved=1),204)
assert pc2.call('platform',f'ads/{ad}')['approved']==1
status(p3,'enable');m2.login('shop',mid2,'test1234');platform_submit(pc2,prod2,201)
passed('EX01 independent authorization, cross-account ownership, linked disabled cannot submit, existing ads retained')
# Existing ordinary and merchant accounts, no reset; admin cannot delete self.
admin.call('shop','accounts?phone=19000000007','DELETE',expect=400)
admin.call('shop','accounts?phone='+p3,'DELETE',expect=204)
m2.login('shop',mid2,'test1234',expect=403)
m2.register(mid2,p3,'merchant',409)
assert any(x['phone']==p3 and x['deleted']==1 for x in admin.call('shop','accounts'))
assert pc2.call('platform',f'ads/{ad}')['id']==ad
assert any(x['id']==prod2 for x in Client().call('shop','products'))
passed('EX02 logical delete preserves history and prevents username/phone reuse')
# Simultaneous independent signups and logins, separate products after approval.
def signup(i):
 c=Client();name='batch-'+tag();phone=number();c.register(name,phone,'merchant');c.login('shop',name,'test1234')
 return c,name,phone,app(c)['id']
with ThreadPoolExecutor(max_workers=8) as pool: batch=list(pool.map(signup,range(8)))
for c,name,phone,id in batch:review(id,'approved')
def sign_and_edit(item):
 c,name,phone,id=item;c.login('shop',name,'test1234');p=product(c,name);mine=c.call('shop','products?manage=1')
 assert [x['id'] for x in mine]==[p];return p
with ThreadPoolExecutor(max_workers=8) as pool: ids=list(pool.map(sign_and_edit,batch))
assert len(set(ids))==8
passed('EX03 eight simultaneous registrations/logins and isolated product ownership')
# Duplicate and replay cases.
Client().register('dup-'+tag(),p1,'user',409)
admin.call('shop',f'merchant-applications/{id2}/approval','PUT',dict(status='approved'),400)
u1.call('shop','merchant-applications','POST',{},201)
u1.call('shop','merchant-applications','POST',{},400)
passed('EX04 duplicate phone, repeat review and repeated pending applications rejected')
print('PASS ALL 18 required cases + 4 additional groups',flush=True)
