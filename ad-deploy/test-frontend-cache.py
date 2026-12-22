"""Check frontend cache policy and guest ad delivery on an isolated instance."""
import hashlib, http.cookiejar, json, os, re, urllib.error, urllib.request
port=int(os.environ["AD_TEST_BASE_PORT"])
assert os.environ.get("AD_TEST_ISOLATED") == "1" and port != 19100
sites={s:f"http://127.0.0.1:{port+i}" for i,s in enumerate(("shop","platform","news","feed"))}
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def req(site,path,method="GET",body=None,expect=200,headers=None):
    h={"Origin":sites[site],**(headers or {})}
    if body is not None: h["Content-Type"]="application/json"
    r=urllib.request.Request(sites[site]+path,data=json.dumps(body).encode() if body is not None else None,method=method,headers=h)
    try: resp=opener.open(r,timeout=10)
    except urllib.error.HTTPError as e: resp=e
    with resp:
        assert resp.status==expect,(site,path,resp.status)
        return resp.read(),resp.headers
for site in sites:
    body,h=req(site,"/")
    assert "no-cache" in h.get("Cache-Control",""),(site,h)
    html=body.decode("utf-8")
    for asset in ("app.js","site-common.js","style.css","forms.css"):
        match=re.search(r'["]'+re.escape(asset)+r'\?v=([0-9a-f]{12})["]',html)
        assert match,(site,asset)
        data,headers=req(site,"/"+asset+"?v="+match.group(1))
        assert hashlib.sha256(data).hexdigest()[:12]==match.group(1),(site,asset)
        assert "no-cache" in headers.get("Cache-Control",""),(site,asset,headers)
    print("PASS cache revalidation and versioned frontend assets:",site,flush=True)
for site in ("news","feed"):
    for phase in ("guest","login","logout"):
        if phase=="login":
            req(site,"/api/session","POST",{"username":site+"-user1","password":"demo123"},201)
        if phase=="logout":
            req(site,"/api/session","DELETE",expect=204)
        session=json.loads(req(site,"/api/session")[0])
        assert bool(session["user"])==(phase=="login")
        ad=json.loads(req(site,"/api/ad-deliveries","POST",{"site":site},201)[0])
        assert ad["delivery"] and ad["title"]
        if phase!="login": assert ad["reason"]=="通用广告"
        print("PASS ad delivery:",site,phase,flush=True)
req("platform","/api/ad-deliveries","POST",{"site":"news"},403)
print("PASS direct platform access remains forbidden")
