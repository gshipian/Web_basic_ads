const { $, escape:esc, api, run, toast, form, dialog, body, thumbnail } = Site;
let products=[],category='';
const yuan = item => item.price_cents == null ? '' : (item.price_cents / 100).toFixed(2);
const acceptedPictureTypes = ['image/jpeg','image/png','image/webp'];
const productEditor = {
  noun:'商品', create:'新增', publish:'新增并上架', success:'商品已上架', active:'已上架', inactive:'已下架',
  titleLabel:'商品名称', titlePlaceholder:'例如 轻量透气跑步鞋', categoryLabel:'商品分类',
  bodyLabel:'商品描述', bodyPlaceholder:'填写主要卖点、规格和适用场景。',
  fields:item=>[
    {name:'price',label:'商品价格（元）',type:'number',min:0,max:9999999.99,step:0.01,value:item ? yuan(item) : '',placeholder:'例如 39.90'},
    {name:'picture',label:'商品图片',type:'file',accept:acceptedPictureTypes.join(','),required:false,wide:true,
      hint:'支持 JPG、PNG、WebP，原图最多 10 MB。图片会缩小后随商品保存。',
      validate:file=>!acceptedPictureTypes.includes(file.type) ? '请选择 JPG、PNG 或 WebP 图片' : file.size > 10*1024*1024 ? '原图不能超过 10 MB' : ''},
    ...(item?.has_image ? [{name:'removeImage',label:'现有图片',wide:true,options:[{value:'0',label:'保留现有图片'},{value:'1',label:'移除现有图片，使用分类配图'}],value:'0'}] : [])
  ],
  prepare:async ({price,picture,...data})=>({...data,price:Number(price).toFixed(2),picture:picture ? await encodePicture(picture) : ''})
};
async function encodePicture(file) {
  const image = await createImageBitmap(file).catch(()=>{ throw Error('无法打开这张图片，请重新选择'); });
  const canvas = document.createElement('canvas');
  try {
    const ratio = Math.min(1, 1200 / Math.max(image.width,image.height));
    canvas.width = Math.max(1, Math.round(image.width * ratio));
    canvas.height = Math.max(1, Math.round(image.height * ratio));
    const context = canvas.getContext('2d');
    context.fillStyle = '#fff';
    context.fillRect(0,0,canvas.width,canvas.height);
    context.drawImage(image,0,0,canvas.width,canvas.height);
  } finally { image.close(); }
  const blob = await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',0.82));
  if (!blob || blob.size > 1024*1024) throw Error('处理后的图片超过 1 MB，请选择更小的图片');
  const buffer = new Uint8Array(await blob.arrayBuffer());
  let binary = '';
  for (const octet of buffer) binary += String.fromCharCode(octet);
  return btoa(binary).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
}
function picture(item, className) {
  const fallback = thumbnail(item.category);
  const src = item.has_image ? `/api/products/${encodeURIComponent(item.id)}/image` : fallback;
  return `<img class="${className}${item.has_image ? ' uploaded-picture' : ''}" src="${src}" alt="${esc(item.has_image ? item.title : item.category + '分类配图')}" ${item.has_image ? `data-picture-fallback="${fallback}"` : ''}>`;
}
function bindPictures(parent) {
  for (const image of parent.querySelectorAll('[data-picture-fallback]')) {
    image.addEventListener('error',()=>{
      image.src = image.dataset.pictureFallback;
      image.classList.remove('uploaded-picture');
    },{once:true});
  }
}
function detail(item) {
  const price = yuan(item);
  dialog(item.title,`${picture(item,'detail-picture')}<span class="category">${esc(item.category)}</span><h2>${esc(item.title)}</h2><p class="product-price">${price ? `¥ ${price}` : '暂未标价'}</p><p class="published-copy">${esc(body(item))}</p>`);
  bindPictures($('dialog-body'));
  if (Site.config.user) api('POST','browsing-events',{product:item.id}).catch(error=>console.warn('Could not record product view',error));
}
function render() {
  const query=$('search').value.trim().toLowerCase();
  const visible=products.filter(item=>item.active&&(!category||item.category===category)&&(!query||(item.title+item.category+body(item)).toLowerCase().includes(query)));
  $('count').textContent=visible.length+' 件精选商品';
  $('content').innerHTML=visible.map(item=>{const price=yuan(item);return `<article class="product">${picture(item,'product-image')}<div class="product-info"><span class="category">${esc(item.category)}</span><h3>${esc(item.title)}</h3><p>${esc(body(item))}</p><div class="product-bottom"><span class="product-price">${price ? '¥ '+price : '暂未标价'}</span><button class="primary" data-product="${item.id}">查看详情</button></div></div></article>`;}).join('') || `<p class="empty">${query ? '没有找到符合搜索条件的商品。' : '当前分类暂无商品。'}</p>`;
  bindPictures($('content'));
  document.querySelectorAll('[data-product]').forEach(button=>button.onclick=run(()=>detail(products.find(item=>item.id==button.dataset.product))));
}
async function reload(){products=await api('GET','products');render();}
async function promote() {
  const active = (await api('GET','products?manage=1')).filter(item => item.active);
  if (!active.length) {
    dialog('推广商品', '<p>暂无已上架商品。请先到商品管理上架商品。</p><button type="button" id="open-product-editor" class="primary">去商品管理</button>');
    $('open-product-editor').onclick = run(() => Site.contentManager(reload,productEditor));
    return;
  }
  const first = active.length === 1 ? active[0] : null;
  const find = id => active.find(item=>String(item.id) === id);
  const landing = item => new URL(`/?product=${encodeURIComponent(item.id)}`, location.origin).href;
  let suggestedTitle = first?.title || '';
  form('推广我的商品', [
    {name:'product', label:'推广商品', value:first?.id || '', wide:true,
      options:[{value:'',label:'选择已上架商品'}, ...active.map(item=>({value:item.id,label:`${item.title} · ${item.category}`}))]},
    {name:'title',label:'广告标题',value:suggestedTitle,placeholder:'可沿用商品名称或输入广告标题',maxLength:200,count:true,wide:true},
    Site.budgetField
  ], async data => {
    await api('POST','ads', {...data,budget:Math.round(Number(data.budget)*100)});
  }, {
    operation:'form-promote-product',
    intro:'选好商品后会自动带入商品分类和详情页。', label:'提交审核', message:'广告已提交，可前往星投广告查看审核进度。',
    onChange:({product}, {changed,input})=>{
      if (changed !== 'product') return;
      const title = input('title');
      const next = find(product)?.title || '';
      if (!title.value.trim() || title.value === suggestedTitle) title.value = next;
      suggestedTitle = next;
    },
    review:data=>{
      const item = find(data.product);
      return Site.reviewSummary([
        ['推广商品',item.title], ['广告标题',data.title], ['分类',item.category],
        ['商品详情页',landing(item)], ['总预算',`¥${Number(data.budget).toFixed(2)}`]
      ], '广告通过审核后开始投放。');
    }
  });
}
const statusText={none:'尚未申请',pending:'待审核',approved:'审核通过',rejected:'审核拒绝'};
const roleText={user:'普通用户',merchant:'商家',admin:'管理员'};
const statusLabel=s=>statusText[s]||s;
async function merchantStatus(){
 const a=await api('GET','merchant-applications/me');
 const notes={none:'提交申请后，管理员审核通过即可管理商品。',pending:'申请正在审核，可继续浏览商城。审核通过后请重新登录。',approved:'已获得商家权限，可以管理自己的商品。推广商品前需关联独立的星投广告商账号。',rejected:'申请未通过，可重新提交。'};
 dialog('商家入驻',`<div class="status-box"><span class="status-pill ${esc(a.status)}">${esc(statusLabel(a.status))}</span><h2>${esc(notes[a.status])}</h2>${a.applied_at?`<p>申请时间：${esc(a.applied_at)}</p>`:''}${a.reviewed_at?`<p>审核时间：${esc(a.reviewed_at)}</p>`:''}${a.reason?`<p>审核意见：${esc(a.reason)}</p>`:''}${['none','rejected'].includes(a.status)?'<button id="apply-merchant" class="primary">提交入驻申请</button>':''}</div>`);
 if($('apply-merchant')) $('apply-merchant').onclick=run(async()=>{
  await api('POST','merchant-applications',{}); toast('申请已提交'); await merchantStatus();
 });
}
function advertiserLink(){
 form('关联星投广告商账号',[
  {name:'username',label:'星投广告商账号',wide:true,autocomplete:'off',maxLength:60},
  {name:'password',label:'星投广告商密码',type:'password',wide:true,autocomplete:'off',maxLength:128}
 ],data=>api('POST','shop-advertisers',data),{
  intro:'请先请星投广告管理员开通广告商账号。使用该账号及密码完成一次性验证；两站手机号须相同，不会自动开通或提升广告平台权限。',
  label:'验证并关联',message:'广告商已关联，可推广商品。'
 });
}
function adminLogin(){
 form('拾光好物管理员登录',Site.accountFields(false),data=>api('POST','session',{...data,loginMode:'admin'}),{
  intro:'仅限本商城管理员，负责商家入驻审核与账户管理。',label:'登录管理后台',onSuccess:()=>location.reload()
 });
}
async function adminWorkspace(){
 const root=$('admin-workspace');
 document.querySelector('main.shop-main').hidden=true;
 document.querySelector('.shop-search').hidden=true;
 $('categories').hidden=true;
 root.hidden=false;
 root.innerHTML=`<div class="admin-heading"><div><h1>账户管理中心</h1><p>审核商家入驻，维护商城账户状态。</p></div><button id="admin-refresh" class="secondary">刷新</button></div>
 <div class="admin-metrics" id="admin-metrics"></div>
 <div class="admin-panel"><nav class="admin-tabs"><button id="tab-applications" class="active">商家申请</button><button id="tab-accounts">用户与商家</button></nav>
 <div class="admin-filters"><input id="admin-search" placeholder="搜索用户名或手机号" aria-label="搜索账号"><select id="admin-role" aria-label="筛选角色" hidden><option value="">全部角色</option><option value="user">普通用户</option><option value="merchant">商家</option></select><select id="admin-state" aria-label="筛选状态"></select></div>
 <div id="admin-results" class="admin-results"></div></div>`;
 let tab='applications',applications=[],accounts=[];
 const stateOptions=()=> {
  const choices=tab==='applications'?[['','全部申请'],['pending','待审核'],['approved','审核通过'],['rejected','审核拒绝']]:[['','全部状态'],['enabled','已启用'],['disabled','已禁用'],['deleted','已删除'],['pending','待审核'],['approved','审核通过'],['rejected','审核拒绝']];
  $('admin-state').innerHTML=choices.map(([v,t])=>`<option value="${v}">${t}</option>`).join('');
  $('admin-role').hidden=tab==='applications';
 };
 const enabled=a=>Number(a.enabled)===1&&!Number(a.deleted);
 const accountState=a=>Number(a.deleted)?'deleted':enabled(a)?'enabled':'disabled';
 const accountStateText=a=>({deleted:'已删除',enabled:'已启用',disabled:'已禁用'})[accountState(a)];
 function renderAdmin(){
  const q=$('admin-search').value.trim().toLowerCase(),state=$('admin-state').value,role=$('admin-role').value;
  const matching=a=>!q||(a.username+' '+a.phone).toLowerCase().includes(q);
  const items=(tab==='applications'?applications:accounts).filter(a=>matching(a)&&(tab==='applications'?
    (!state||a.status===state):(!role||a.role===role)&&(!state||accountState(a)===state||a.application_status===state)));
  $('admin-results').innerHTML=items.map(a=>tab==='applications'?`
    <article class="admin-record"><div class="record-main"><h3>${esc(a.username)} <span class="status-pill ${esc(a.status)}">${esc(statusLabel(a.status))}</span></h3>
    <p>${esc(a.phone)} · 申请于 ${esc(a.applied_at)}</p>${a.reviewed_at?`<small>处理于 ${esc(a.reviewed_at)} · ${esc(a.reviewer||'')}</small>`:''}${a.reason?`<p class="record-note">审核意见：${esc(a.reason)}</p>`:''}</div>
    <div class="record-actions">${a.status==='pending'&&enabled(a)?`<button class="primary" data-review="${a.id}" data-state="approved">通过</button><button class="secondary" data-review="${a.id}" data-state="rejected">拒绝</button>`:''}</div></article>`:`
    <article class="admin-record"><div class="record-main"><h3>${esc(a.username)} <span class="status-pill ${esc(accountState(a))}">${esc(accountStateText(a))}</span></h3><p>${esc(a.phone)} · ${esc(roleText[a.role])} · 入驻：${esc(statusLabel(a.application_status))}</p><small>注册时间：${esc(a.created_at||'历史账户，时间未记录')}</small></div>
    <div class="record-actions">${Number(a.deleted)?'':`<button class="secondary" data-phone="${esc(a.phone)}" data-action="${enabled(a)?'disable':'enable'}">${enabled(a)?'禁用':'恢复'}</button><button class="danger-button" data-phone="${esc(a.phone)}" data-action="delete">删除</button>`}</div></article>`).join('')||'<p class="empty">暂无符合条件的记录。</p>';
  root.querySelectorAll('[data-review]').forEach(button=>button.onclick=run(()=>{
    const a=applications.find(x=>String(x.id)===button.dataset.review),status=button.dataset.state;
    form(status==='approved'?'通过商家申请':'拒绝商家申请',[{name:'reason',label:'审核意见',wide:true,type:'textarea',maxLength:500,required:status==='rejected'}],async data=>{
      await api('PUT','merchant-applications/'+a.id+'/approval',{status,reason:data.reason});
    },{intro:'申请人：'+a.username,label:'确认审核',message:'审核已完成',onSuccess:load});
  }));
  root.querySelectorAll('[data-action]').forEach(button=>button.onclick=run(async()=>{
    const a=accounts.find(x=>x.phone===button.dataset.phone),action=button.dataset.action;
    const label={enable:'恢复',disable:'禁用',delete:'删除'}[action];
    if(!window.confirm('确认'+label+'账号 '+a.username+'？'+(action==='delete'?'账号将逻辑删除，历史商品及广告记录保留。':'')))return;
    if(action==='delete')await api('DELETE','accounts?phone='+encodeURIComponent(a.phone));
    else await api('PUT','accounts/status',{phone:a.phone,action});
    toast('操作成功');await load();
  }));
 }
 async function load(){
  [applications,accounts]=await Promise.all([api('GET','merchant-applications'),api('GET','accounts')]);
  $('admin-metrics').innerHTML=[['待审核',applications.filter(a=>a.status==='pending').length],['普通用户',accounts.filter(a=>a.role==='user'&&!Number(a.deleted)).length],['商家',accounts.filter(a=>a.role==='merchant'&&!Number(a.deleted)).length],['禁用账户',accounts.filter(a=>!enabled(a)&&!Number(a.deleted)).length]].map(([name,n])=>`<div><span>${name}</span><strong>${n}</strong></div>`).join('');
  renderAdmin();
 }
 for(const t of ['applications','accounts']) $('tab-'+t).onclick=()=>{
  tab=t;for(const x of ['applications','accounts'])$('tab-'+x).classList.toggle('active',x===t); stateOptions();renderAdmin();
 };
 $('admin-search').oninput=renderAdmin;$('admin-state').onchange=renderAdmin;$('admin-role').onchange=renderAdmin;$('admin-refresh').onclick=run(load);
 stateOptions();await load();
}
async function start(){
 category=Site.openCategory();
 const cfg=await Site.init();
 $('admin-login').hidden=Boolean(cfg.user);$('admin-login').onclick=run(adminLogin);
 if(cfg.role==='admin'){await adminWorkspace();return;}
 await reload();
 if(cfg.role==='user'||cfg.role==='merchant'){
  $('merchant-status').hidden=false;$('merchant-status').onclick=run(merchantStatus);
 }
 Site.bindSearch(render);
 $('explore').onclick=()=>$('products').scrollIntoView({behavior:'smooth'});
 if(cfg.role==='merchant'){
  $('manage').hidden=false;$('create-ad').hidden=false;$('advertiser-link').hidden=false;
  $('advertiser-link').onclick=run(advertiserLink);
  $('manage').onclick=run(()=>Site.contentManager(reload,productEditor));
  $('create-ad').onclick=run(promote);
 }
 const landing = new URL(location.href);
 const id = landing.searchParams.get('product');
 if (id === null) return;
 landing.searchParams.delete('product');
 history.replaceState(history.state,'',landing);
 if (performance.getEntriesByType('navigation')[0]?.type === 'reload') return;
 const item = products.find(x=>String(x.id)===id&&x.active);
 if (item) {
  Site.reportOperation('view', 'product-details', item.id);
  detail(item);
 }
}
start().catch(e=>toast(e.message));
