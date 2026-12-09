const { $,escape:esc,api,toast,run,form }=Site;
let cfg,current='overview',ads=[],stats=[];
const money=value=>'¥ '+(Number(value||0)/100).toFixed(2);
const dateValue=value=>new Date(String(value).replace(/[\u00a0\u202f]/g,' '));
const siteName=value=>({news:'知澜新闻',feed:'拾野社区'}[value]||value);
const sum=(rows,key)=>rows.reduce((n,row)=>n+Number(row[key]||0),0);
const status=ad=>ad.approved===0?['待审核','warn']:ad.approved===-1?['已驳回','bad']:!ad.active?['已暂停','']:Number(ad.budget)-Number(ad.spent)<11?['预算不足','warn']:dateValue(ad.ends)<new Date()?['已结束','']:dateValue(ad.starts)>new Date()?['未开始','']:['投放中','good'];
const table=(headers,rows)=>`<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')||`<tr><td colspan="${headers.length}" class="empty">暂无数据</td></tr>`}</tbody></table></div>`;
const panel=(title,content)=>`<section class="panel"><div class="panel-head"><h2>${title}</h2></div>${content}</section>`;
function nav(){const tabs=[['overview','业务总览']];if(['admin','merchant'].includes(cfg.role))tabs.push(['ads','广告管理']);if(['admin','publisher'].includes(cfg.role))tabs.push(['slots','广告位管理']);tabs.push(['stats','效果报表']);if(cfg.role==='admin')tabs.push(['members','会员管理'],['profiles','兴趣档案']);$('platform-nav').innerHTML=tabs.map(([id,name])=>`<button data-tab="${id}" class="${current===id?'active':''}">${name}</button>`).join('');document.querySelectorAll('[data-tab]').forEach(button=>button.onclick=run(()=>load(button.dataset.tab)));}
async function load(tab=current){current=tab;nav();const titles={overview:'业务总览',ads:'广告管理',slots:'广告位管理',stats:'效果报表',members:'会员管理',profiles:'兴趣档案'};$('page-title').textContent=titles[tab];$('breadcrumb').textContent=titles[tab];$('page-description').textContent={overview:'掌握投放进度，关注每一次有效触达。',ads:'查看审核进度，管理投放状态与预算。',slots:'维护媒体资源，让每一个广告位发挥价值。',stats:'用实际曝光、点击与费用衡量广告效果。',members:'管理平台成员及其账户状态。',profiles:'查看浏览兴趣，维护用户推荐档案。'}[tab];$('metrics').hidden=tab!=='overview';$('workspace').innerHTML='<p class="empty">正在加载数据…</p>';
 if(['overview','ads','stats'].includes(tab)){stats=await api('stats');ads=['admin','merchant'].includes(cfg.role)?await api('ads'):[];}
 if(tab==='overview'){
  const impressions=sum(stats,'impressions'),clicks=sum(stats,'clicks');const figures=[['累计曝光',impressions.toLocaleString(),'有效广告展示'],['累计点击',clicks.toLocaleString(),'有效广告点击'],[cfg.role==='publisher'?'累计收益':'累计花费',money(sum(stats,'cents')),'按有效事件结算'],['点击率',impressions?(clicks/impressions*100).toFixed(2)+'%':'0.00%','点击 / 曝光']];
  $('metrics').innerHTML=figures.map(([label,value,note])=>`<article class="metric"><span>${label}</span><strong>${value}</strong><small>${note}</small></article>`).join('');
  const top=[...stats].sort((a,b)=>b.impressions-a.impressions).slice(0,6);const max=Math.max(1,...top.map(x=>Number(x.impressions)));
  $('workspace').innerHTML=`<div class="overview-grid">${panel('广告曝光概览',`<div class="chart">${top.map(row=>`<div class="bar-row"><span>${esc(row.title)} · ${esc(siteName(row.site))}</span><div class="bar-track"><span style="width:${Number(row.impressions)/max*100}%"></span></div><b>${row.impressions}</b></div>`).join('')||'<p class="empty">有投放数据后，效果将在这里呈现。</p>'}</div>`)}${panel('创意灵感',`<img class="inspiration" src="assets/creative.webp" alt="广告创意拼贴"><div class="inspiration-copy"><strong>让好创意，遇见真实兴趣。</strong><p>素材、商品与受众，共同构成一次有方向的投放。</p></div>`)}</div>`+panel(cfg.role==='publisher'?'媒体投放表现':'投放进度',cfg.role==='publisher'?statsTable():adsTable(ads.slice(0,5)));
 }else if(tab==='ads')$('workspace').innerHTML=(cfg.role==='merchant'?'<div class="toolbar"><button id="new-ad" class="primary">创建广告</button></div>':'')+panel('我的广告',adsTable(ads));
 else if(tab==='stats')$('workspace').innerHTML=panel('曝光、点击与结算',statsTable());
 else if(tab==='slots'){
  const rows=await api('slots');$('workspace').innerHTML=panel('广告位资源',table(['媒体网站','广告位','状态','操作'],rows.map(row=>`<tr><td>${esc(siteName(row.site))}</td><td>${esc(row.name)}</td><td><span class="badge ${row.active?'good':''}">${row.active?'已启用':'已停用'}</span></td><td><button data-slot="${row.id}">设置</button></td></tr>`)));
  document.querySelectorAll('[data-slot]').forEach(button=>button.onclick=()=>{const row=rows.find(x=>x.id==button.dataset.slot);form('设置广告位',[{name:'name',label:'广告位名称',value:row.name},{name:'active',label:'状态',value:row.active,options:[{value:1,label:'启用'},{value:0,label:'停用'}]}],async data=>{await api('slot-save',{...data,site:row.site});await load();});});
 }else if(tab==='members'){
  const rows=await api('members');$('workspace').innerHTML='<div class="toolbar"><button id="add-member" class="primary">新增会员</button></div>'+panel('平台成员',table(['账户','角色','状态','操作'],rows.map(row=>`<tr><td>${esc(row.username)}</td><td>${esc({admin:'管理员',merchant:'广告主',publisher:'媒体方',user:'普通用户'}[row.role]||row.role)}</td><td><span class="badge ${row.enabled?'good':''}">${row.enabled?'正常':'已禁用'}</span></td><td>${row.role==='admin'?'—':`<button data-member="${esc(row.username)}" data-enabled="${row.enabled?0:1}">${row.enabled?'禁用':'启用'}</button>`}</td></tr>`)));
  $('add-member').onclick=()=>form('新增会员',[{name:'username',label:'账户'},{name:'password',label:'初始密码',type:'password'},{name:'role',label:'角色',options:[{value:'merchant',label:'广告主'},{value:'publisher',label:'媒体方'},{value:'user',label:'普通用户'}]}],async data=>{await api('member-add',data);await load();});
  document.querySelectorAll('[data-member]').forEach(button=>button.onclick=run(async()=>{await api('member-toggle',{username:button.dataset.member,enabled:button.dataset.enabled});await load();}));
 }else if(tab==='profiles'){
  const rows=await api('profiles');$('workspace').innerHTML=panel('浏览兴趣记录',table(['用户标识','兴趣分类','累计浏览次数','操作'],rows.map(row=>`<tr><td>${esc(row.who)}</td><td>${esc(row.category)}</td><td>${row.views}</td><td><button data-profile="${esc(row.who)}">清空档案</button></td></tr>`)));
  document.querySelectorAll('[data-profile]').forEach(button=>button.onclick=run(async()=>{if(confirm('确认清空该用户的浏览兴趣？')){await api('clear',{who:button.dataset.profile});await load();}}));
 }
 if($('new-ad'))$('new-ad').onclick=()=>form('创建广告',[
  {name:'title',label:'广告标题'},
  {name:'category',label:'商品分类',options:['数码','运动','食品','服饰','家居']},
  {name:'product',label:'商品编号'},
  {name:'landing',label:'商品详情页地址',type:'url'},
  {name:'budget',label:'投放预算（元）',type:'number',min:.11,step:'.01',value:10}
 ],async data=>{await api('submit',{...data,budget:Math.round(Number(data.budget)*100)});await load();},'提交审核');
 document.querySelectorAll('[data-review]').forEach(button=>button.onclick=()=>form('审核广告',[{name:'approved',label:'审核结果',options:[{value:1,label:'审核通过'},{value:-1,label:'驳回'}]},{name:'reason',label:'审核说明',type:'textarea'}],async data=>{await api('review',{...data,id:button.dataset.review});await load();},'提交审核结果'));
 document.querySelectorAll('[data-toggle]').forEach(button=>button.onclick=run(async()=>{await api('toggle',{id:button.dataset.toggle,active:button.dataset.active});await load();}));
 document.querySelectorAll('[data-edit-ad]').forEach(button=>button.onclick=()=>{const row=ads.find(x=>x.id==button.dataset.editAd);const date=value=>{const d=dateValue(value);const pad=x=>String(x).padStart(2,'0');return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;};form('修改广告并重新审核',[{name:'title',label:'广告标题',value:row.title},{name:'category',label:'分类',value:row.category},{name:'product',label:'商品标识',value:row.product},{name:'landing',label:row.landing.startsWith('SHOP_URL')?'商品落地页（留空沿用原商品页）':'商品落地页',type:'url',value:row.landing.startsWith('SHOP_URL')?'':row.landing,required:!row.landing.startsWith('SHOP_URL')},{name:'starts',label:'开始时间（年-月-日 时:分:秒）',value:date(row.starts)},{name:'ends',label:'结束时间（年-月-日 时:分:秒）',value:date(row.ends)}],async data=>{await api('ad-edit',{...data,landing:data.landing||row.landing,id:row.id});await load();},'保存并提交');});
}
function adsTable(rows){return table(['广告名称','分类','状态','预算','已花费','审核说明','操作'],rows.map(row=>{const [label,color]=status(row);return `<tr><td>${esc(row.title)}</td><td>${esc(row.category)}</td><td><span class="badge ${color}">${label}</span></td><td>${money(row.budget)}</td><td>${money(row.spent)}</td><td>${esc(row.reason||'—')}</td><td>${cfg.role==='admin'?`<button data-review="${row.id}">审核</button>`:''}${row.approved===1?`<button data-toggle="${row.id}" data-active="${row.active?0:1}">${row.active?'暂停':'恢复'}</button>`:''}${cfg.role==='merchant'?`<button data-edit-ad="${row.id}">修改</button>`:''}</td></tr>`; }));}
function statsTable(){return table(['广告','媒体网站','曝光量','点击量','点击率','结算金额'],stats.map(row=>`<tr><td>${esc(row.title)}</td><td>${esc(siteName(row.site))}</td><td>${row.impressions}</td><td>${row.clicks}</td><td>${Number(row.impressions)?(row.clicks/row.impressions*100).toFixed(2):'0.00'}%</td><td>${money(row.cents)}</td></tr>`));}
async function start(){
 cfg=await Site.init();const target=new URLSearchParams(location.search).get('target');
 const go=async()=>{const result=await api('authorize?target='+encodeURIComponent(target));location.href=result.url;};
 $('login-form').onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{await api('login',{username:$('username').value,password:$('password').value});if(target)await go();else location.reload();}catch(error){$('login-error').textContent=error.message;}finally{button.disabled=false;}};
 if(cfg.user&&target){$('continue').hidden=false;$('continue').onclick=run(go);$('login-identity').textContent='当前账户：'+cfg.user;}
 if(cfg.user&&!target&&['admin','merchant','publisher'].includes(cfg.role)){$('login-screen').hidden=true;$('dashboard').hidden=false;await load();$('refresh').onclick=run(()=>load());}
 else if(cfg.user&&!target)$('login-identity').textContent='你已登录，可返回原网站继续浏览。';
}
start().catch(e=>toast(e.message));
