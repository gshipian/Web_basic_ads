const { $,escape:esc,api,toast,run,form }=Site;
let cfg,current='overview',ads=[],stats=[];
const money=value=>'¥ '+(Number(value||0)/100).toFixed(2);
const dateValue=value=>new Date(String(value).replace(/[\u00a0\u202f]/g,' '));
const siteName=value=>({news:'知澜新闻',feed:'拾野社区'}[value]||value);
const sum=(rows,key)=>rows.reduce((n,row)=>n+Number(row[key]||0),0);
const status=ad=>ad.approved===0?['待审核','warn']:ad.approved===-1?['已驳回','bad']:!ad.active?['已暂停','']:Number(ad.budget)-Number(ad.spent)<11?['预算不足','warn']:dateValue(ad.ends)<new Date()?['已结束','']:dateValue(ad.starts)>new Date()?['未开始','']:['投放中','good'];
const table=(headers,rows)=>`<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')||`<tr><td colspan="${headers.length}" class="empty">暂无数据</td></tr>`}</tbody></table></div>`;
const panel=(title,content)=>`<section class="panel"><div class="panel-head"><h2>${title}</h2></div>${content}</section>`;
const reviewMessage = '提交后进入审核。通过审核后按投放时间和预算展示。';
const adTitle = {name:'title',label:'广告标题',placeholder:'例如 通勤降噪耳机',maxLength:200,count:true,wide:true};
const adCategory = value => ({name:'category',label:'商品分类',value,options:[{value:'',label:'选择商品分类'}, ...Site.categoryOptions(value)]});
const adProduct = {name:'product',label:'商品编号',placeholder:'输入商品的唯一编号',maxLength:50};
const landingField = {
 name:'landing',label:'商品详情页地址',type:'url',placeholder:'https://example.com/product/1',maxLength:500,wide:true,
 validate:value=>{
  try {
   const url = new URL(value);
   if (/^https?:\/\//i.test(value) && url.hostname && !url.username && !url.password) return '';
  } catch {}
  return '请输入以 https:// 或 http:// 开头的完整商品地址';
 }
};
const adSections = [
 {label:'广告创意与商品',fields:['catalog','title','category','product','landing']},
 {label:'投放预算',fields:['budget']}
];
const adSummary = data => [['广告标题',data.title],['商品分类',data.category],['商品编号',data.product],['商品详情页',data.landing]];
function editableDate(value) {
 const date = dateValue(value);
 if (Number.isNaN(date.getTime())) return '';
 const pad = n => String(n).padStart(2,'0');
 return `${date.getFullYear()}-${pad(date.getMonth()+1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
const sqlDate = value => (value.length === 16 ? value + ':00' : value).replace('T',' ');
async function openNewAd(button) {
 let products = [];
 button.disabled = true;
 button.textContent = '正在加载商品…';
 try {
  if (cfg.shop) {
   const response = await fetch(new URL('/api/products',cfg.shop), {credentials:'omit',signal:AbortSignal.timeout(2500)});
   if (response.ok) products = (await response.json()).filter(item=>item.active);
  }
 } catch {
  // Campaigns can also be created from a manually entered product.
 } finally {
  button.disabled = false;
  button.textContent = '创建广告';
 }
 if (!button.isConnected) return;
 const find = id => products.find(item=>String(item.id) === id);
 const catalog = {name:'catalog',label:'从商城选择商品',required:false,wide:true,
  options:[{value:'',label:'手动填写或选择商城商品'}, ...products.map(item=>({value:item.id,label:`${item.title} · ${item.category}（#${item.id}）`}))],
  hint:'选择商品会带入编号、分类和详情页地址，可继续编辑。'};
 const fields = [...(products.length ? [catalog] : []), adTitle, adCategory(), adProduct, landingField, Site.budgetField];
 let suggestedTitle = '';
 form('创建广告', fields, async ({catalog,...data})=>{
  await api('POST','ads',{...data,landing:new URL(data.landing).href,budget:Math.round(Number(data.budget)*100)});
 }, {
  operation:'form-create-ad',
  intro:products.length ? '可以直接带入商城商品，也可以手动填写推广信息。' : '请手动填写要推广的商品信息和总预算。',
  label:'提交审核',message:'广告已提交审核',onSuccess:()=>load(),sections:adSections,
  review:data=>Site.reviewSummary([...adSummary(data),['总预算',money(Math.round(Number(data.budget)*100))]],reviewMessage),
  onChange:({catalog}, {changed,input})=>{
   if (changed !== 'catalog') return;
   const item = find(catalog);
   if (!item) return;
   const title = input('title');
   if (!title.value.trim() || title.value === suggestedTitle) title.value = item.title;
   suggestedTitle = item.title;
   const category = input('category');
   if (![...category.options].some(option=>option.value === item.category)) category.add(new Option(item.category, item.category));
   category.value = item.category;
   input('product').value = item.id;
   const url = new URL('/',cfg.shop);
   url.searchParams.set('product',item.id);
   input('landing').value = url.href;
  }
 });
}
function editAd(row) {
 const originalLanding = row.landing || '';
 const internal = originalLanding.startsWith('SHOP_URL');
 const resolvedLanding = internal ? (cfg.shop ? originalLanding.replace('SHOP_URL',cfg.shop.replace(/\/$/,'')) : '沿用原商品页') : originalLanding;
 const fields = [
  {...adTitle,value:row.title}, adCategory(row.category), {...adProduct,value:row.product},
  {...landingField,value:internal ? '' : originalLanding,required:!internal,hint:internal ? '留空继续使用原商城商品页。' : undefined},
  {name:'starts',label:'开始时间',type:'datetime-local',step:1,value:editableDate(row.starts)},
  {name:'ends',label:'结束时间',type:'datetime-local',step:1,value:editableDate(row.ends),
   validate:(value,data)=>data.starts && sqlDate(value) <= sqlDate(data.starts) ? '结束时间要晚于开始时间' : ''}
 ];
 form('修改广告',fields,async data=>{
  await api('PATCH','ads/'+row.id,{...data,landing:data.landing ? new URL(data.landing).href : originalLanding,starts:sqlDate(data.starts),ends:sqlDate(data.ends)});
 }, {
  operation:'form-edit-ad',
  intro:'修改后的广告需要重新审核。', label:'保存并提交审核', message:'修改已保存，广告已重新提交审核',onSuccess:()=>load(),
  sections:[adSections[0],{label:'投放时间',fields:['starts','ends']}],
  review:data=>Site.reviewSummary([...adSummary({...data,landing:data.landing || resolvedLanding}),['开始时间',sqlDate(data.starts)],['结束时间',sqlDate(data.ends)]],reviewMessage)
 });
}
function reviewAd(row) {
 form('审核广告', [
  {name:'approved',label:'审核结果',value:'',options:[{value:'',label:'请选择审核结果'},{value:1,label:'审核通过'},{value:-1,label:'驳回'}],wide:true},
  {name:'reason',label:'审核说明',type:'textarea',rows:4,required:data=>data.approved === '-1',maxLength:500,count:true,
   placeholder:'驳回时请说明需修改的内容。',hint:'广告主可以在广告管理中查看。'}
 ], data=>api('PUT','ads/'+row.id+'/approval',data), {
  operation:'form-review-ad',
  intro:`正在审核「${row.title}」，总预算 ${money(row.budget)}。`, label:'提交审核结果',message:'审核结果已保存',onSuccess:()=>load()
 });
}
function nav(){const tabs=[['overview','业务总览']];if(['admin','merchant'].includes(cfg.role))tabs.push(['ads','广告管理']);if(['admin','publisher'].includes(cfg.role))tabs.push(['slots','广告位管理']);tabs.push(['stats','效果报表']);if(cfg.role==='admin')tabs.push(['members','会员管理'],['profiles','兴趣档案']);$('platform-nav').innerHTML=tabs.map(([id,name])=>`<button data-tab="${id}" class="${current===id?'active':''}">${name}</button>`).join('');document.querySelectorAll('[data-tab]').forEach(button=>button.onclick=run(()=>load(button.dataset.tab)));}
async function load(tab=current){current=tab;nav();const titles={overview:'业务总览',ads:'广告管理',slots:'广告位管理',stats:'效果报表',members:'会员管理',profiles:'兴趣档案'};$('page-title').textContent=titles[tab];$('breadcrumb').textContent=titles[tab];$('page-description').textContent={overview:'掌握投放进度，关注每一次有效触达。',ads:'查看审核进度，管理投放状态与预算。',slots:'维护媒体资源，让每一个广告位发挥价值。',stats:'用实际曝光、点击与费用衡量广告效果。',members:'管理平台成员及其账户状态。',profiles:'查看浏览兴趣，维护用户推荐档案。'}[tab];$('metrics').hidden=tab!=='overview';$('workspace').innerHTML='<p class="empty">正在加载数据…</p>';
 if(['overview','ads','stats'].includes(tab)){stats=await api('GET','stats');ads=['admin','merchant'].includes(cfg.role)?await api('GET','ads'):[];}
 if(tab==='overview'){
  const impressions=sum(stats,'impressions'),clicks=sum(stats,'clicks');const figures=[['累计曝光',impressions.toLocaleString(),'有效广告展示'],['累计点击',clicks.toLocaleString(),'有效广告点击'],[cfg.role==='publisher'?'累计收益':'累计花费',money(sum(stats,'cents')),'按有效事件结算'],['点击率',impressions?(clicks/impressions*100).toFixed(2)+'%':'0.00%','点击 / 曝光']];
  $('metrics').innerHTML=figures.map(([label,value,note])=>`<article class="metric"><span>${label}</span><strong>${value}</strong><small>${note}</small></article>`).join('');
  const top=[...stats].sort((a,b)=>b.impressions-a.impressions).slice(0,6);const max=Math.max(1,...top.map(x=>Number(x.impressions)));
  $('workspace').innerHTML=`<div class="overview-grid">${panel('广告曝光概览',`<div class="chart">${top.map(row=>`<div class="bar-row"><span>${esc(row.title)} · ${esc(siteName(row.site))}</span><div class="bar-track"><span style="width:${Number(row.impressions)/max*100}%"></span></div><b>${row.impressions}</b></div>`).join('')||'<p class="empty">有投放数据后，效果将在这里呈现。</p>'}</div>`)}${panel('创意灵感',`<img class="inspiration" src="assets/creative.webp" alt="广告创意拼贴"><div class="inspiration-copy"><strong>让好创意，遇见真实兴趣。</strong><p>素材、商品与受众，共同构成一次有方向的投放。</p></div>`)}</div>`+panel(cfg.role==='publisher'?'媒体投放表现':'投放进度',cfg.role==='publisher'?statsTable():adsTable(ads.slice(0,5)));
 }else if(tab==='ads')$('workspace').innerHTML=(cfg.role==='merchant'?'<div class="toolbar"><button id="new-ad" class="primary">创建广告</button></div>':'')+panel('我的广告',adsTable(ads));
 else if(tab==='stats')$('workspace').innerHTML=panel('曝光、点击与结算',statsTable());
 else if(tab==='slots'){
  const rows=await api('GET','slots');$('workspace').innerHTML=panel('广告位资源',table(['媒体网站','广告位','状态','操作'],rows.map(row=>`<tr><td>${esc(siteName(row.site))}</td><td>${esc(row.name)}</td><td><span class="badge ${row.active?'good':''}">${row.active?'已启用':'已停用'}</span></td><td><button data-slot="${row.id}">设置</button></td></tr>`)));
  document.querySelectorAll('[data-slot]').forEach(button=>button.onclick=()=>{
   const row = rows.find(item=>String(item.id)===button.dataset.slot);
   form('设置广告位', [
    {name:'name',label:'广告位名称',value:row.name,placeholder:'例如 文章末尾推荐位',maxLength:80,count:true,wide:true},
    {name:'active',label:'展示状态',value:row.active,options:[{value:1,label:'启用'},{value:0,label:'停用'}],wide:true,
     hint:'停用后，这个广告位将暂停展示广告。'}
   ], data=>api('PUT','slots/'+encodeURIComponent(row.site),data), {
    operation:'form-edit-slot',
    intro:'媒体网站 · '+siteName(row.site),message:'广告位设置已保存',onSuccess:()=>load()
   });
  });
 }else if(tab==='members'){
  const rows=await api('GET','members');$('workspace').innerHTML='<div class="toolbar"><button id="add-member" class="primary">新增会员</button></div>'+panel('平台成员',table(['账户','角色','状态','操作'],rows.map(row=>`<tr><td>${esc(row.username)}</td><td>${esc({admin:'管理员',merchant:'广告主',publisher:'媒体方',user:'普通用户'}[row.role]||row.role)}</td><td><span class="badge ${row.enabled?'good':''}">${row.enabled?'正常':'已禁用'}</span></td><td>${row.role==='admin'?'—':`<button data-member="${esc(row.username)}" data-enabled="${row.enabled?0:1}">${row.enabled?'禁用':'启用'}</button>${row.role==='user'&&row.enabled?`<button data-authorize="${esc(row.username)}">授权广告商</button>`:''}`}</td></tr>`)));
  document.querySelectorAll('[data-authorize]').forEach(button=>button.onclick=run(async()=>{
    if(!window.confirm('将 '+button.dataset.authorize+' 授权为广告商？该操作不会改变商城角色，也不会自动建立关联。'))return;
    await api('PUT','members/merchant-authorization',{username:button.dataset.authorize});toast('已授权广告商，请重新登录');await load();
  }));
  $('add-member').onclick=()=>form('新增会员', [
   ...Site.accountFields(true,'',true),
   {name:'role',label:'平台角色',options:[{value:'',label:'请选择角色'},{value:'merchant',label:'广告主'},
    {value:'publisher',label:'媒体方'},{value:'user',label:'普通用户'}]}
  ], data=>api('POST','members',data), {
   operation:'form-add-member',
   label:'创建会员',message:'会员已创建',onSuccess:()=>load(),
   preview:'<p class="form-intro" data-role-description hidden></p>',
   onChange:({role},{element})=>{
    const hint = element.querySelector('[data-role-description]');
    hint.textContent = {merchant:'广告主可创建广告、管理投放并查看报表。',publisher:'媒体方可管理广告位并查看报表。',user:'普通用户可登录平台个人账户。'}[role] || '';
    hint.hidden = !hint.textContent;
   }
  });
  document.querySelectorAll('[data-member]').forEach(button=>button.onclick=run(async()=>{await api('PATCH','members?username='+encodeURIComponent(button.dataset.member),{enabled:button.dataset.enabled});await load();}));
 }else if(tab==='profiles'){
  const rows=await api('GET','profiles');$('workspace').innerHTML=panel('浏览兴趣记录',table(['用户标识','兴趣分类','累计浏览次数','操作'],rows.map(row=>`<tr><td>${esc(row.who)}</td><td>${esc(row.category)}</td><td>${row.views}</td><td><button data-profile="${esc(row.who)}">清空档案</button></td></tr>`)));
  document.querySelectorAll('[data-profile]').forEach(button=>button.onclick=run(async()=>{
   if (!Site.confirmOperation('确认清空该用户的浏览兴趣？', 'clear-profile')) return;
   await api('DELETE','profiles?who='+encodeURIComponent(button.dataset.profile));
   await load();
  }));
 }
 if($('new-ad')) $('new-ad').onclick=run(event=>openNewAd(event.currentTarget));
 document.querySelectorAll('[data-review]').forEach(button=>button.onclick=()=>reviewAd(ads.find(row=>String(row.id)===button.dataset.review)));
 document.querySelectorAll('[data-toggle]').forEach(button=>button.onclick=run(async()=>{await api('PUT','ads/'+button.dataset.toggle+'/status',{active:button.dataset.active});await load();}));
 document.querySelectorAll('[data-edit-ad]').forEach(button=>button.onclick=()=>editAd(ads.find(row=>String(row.id)===button.dataset.editAd)));
}
function adsTable(rows){return table(['广告名称','分类','状态','预算','已花费','审核说明','操作'],rows.map(row=>{const [label,color]=status(row);return `<tr><td>${esc(row.title)}</td><td>${esc(row.category)}</td><td><span class="badge ${color}">${label}</span></td><td>${money(row.budget)}</td><td>${money(row.spent)}</td><td>${esc(row.reason||'—')}</td><td>${cfg.role==='admin'?`<button data-review="${row.id}">审核</button>`:''}${row.approved===1?`<button data-toggle="${row.id}" data-active="${row.active?0:1}">${row.active?'暂停':'恢复'}</button>`:''}${cfg.role==='merchant'?`<button data-edit-ad="${row.id}">修改</button>`:''}</td></tr>`; }));}
function statsTable(){return table(['广告','媒体网站','曝光量','点击量','点击率','结算金额'],stats.map(row=>`<tr><td>${esc(row.title)}</td><td>${esc(siteName(row.site))}</td><td>${row.impressions}</td><td>${row.clicks}</td><td>${Number(row.impressions)?(row.clicks/row.impressions*100).toFixed(2):'0.00'}%</td><td>${money(row.cents)}</td></tr>`));}
async function start(){
 cfg=await Site.init();
 Site.mountLogin($('login-form'));
 if(cfg.user&&['admin','merchant','publisher'].includes(cfg.role)){
  $('login-screen').hidden=true;$('dashboard').hidden=false;await load();$('refresh').onclick=run(()=>load());
 }else if(cfg.user){
  $('login-form').hidden=true;$('personal-logout').hidden=false;
  $('login-identity').textContent='已登录本站：'+cfg.user;
  $('personal-logout').onclick=run(async()=>{await api('DELETE','session');location.reload();});
 }
}
start().catch(e=>toast(e.message));
