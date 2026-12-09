const { $, escape:esc, api, run, toast, form, dialog, body, thumbnail } = Site;
let products=[],category='';
const prices={1:'199',2:'269',3:'39.9'};
async function detail(item) {
  await api('browse',{product:item.id,category:item.category},Site.config.platform);
  dialog(item.title,`<img class="detail-picture" src="${thumbnail(item.category)}" alt="${esc(item.title)}插图"><span class="category">${esc(item.category)}</span><h2>${esc(item.title)}</h2><p>${esc(body(item))}</p><p class="muted">用心挑选，发现适合自己的生活好物。</p>`);
  history.replaceState(null,'','?product='+item.id);
}
function render() {
  const query=$('search').value.trim();
  const visible=products.filter(item=>item.active&&(!category||item.category===category)&&(!query||(item.title+item.category).includes(query)));
  $('count').textContent=visible.length+' 件精选商品';
  $('content').innerHTML=visible.map(item=>`<article class="product"><img class="product-image" src="${thumbnail(item.category)}" alt="${esc(item.title)}插图"><div class="product-info"><span class="category">${esc(item.category)}</span><h3>${esc(item.title)}</h3><p>${esc(body(item))}</p><div class="product-bottom"><span class="product-price">${prices[item.id]?'¥ '+prices[item.id]:'精选好物'}<small>${prices[item.id]?'参考价':'发现日常的美好'}</small></span><button class="primary" data-product="${item.id}">查看详情</button></div></div></article>`).join('') || '<p class="empty">没有找到相关商品，试试其他关键词。</p>';
  document.querySelectorAll('[data-product]').forEach(button=>button.onclick=run(()=>detail(products.find(item=>item.id==button.dataset.product))));
}
async function reload(){products=await api('content');render();}
async function start(){
 const cfg=await Site.init();await reload();
 $('search-form').onsubmit=e=>{e.preventDefault();render();};$('search').oninput=render;
 document.querySelectorAll('[data-category]').forEach(button=>button.onclick=()=>{category=button.dataset.category;document.querySelectorAll('[data-category]').forEach(x=>x.classList.toggle('active',x===button));render();});
 $('explore').onclick=()=>$('products').scrollIntoView({behavior:'smooth'});
 if(cfg.role==='merchant'){
  $('manage').hidden=false;$('create-ad').hidden=false;
  $('manage').onclick=()=>Site.contentManager(products,reload);
  $('create-ad').onclick=()=>form('推广我的商品',[
   {name:'product',label:'推广商品',options:products.filter(x=>x.active).map(x=>({value:x.id,label:x.title}))},
   {name:'title',label:'广告标题',value:'发现值得入手的好物'},
   {name:'budget',label:'投放预算（元）',type:'number',min:.11,step:'.01',value:10}
  ],async data=>{const item=products.find(x=>x.id==data.product);if(!item)throw Error('请选择商品');await api('submit',{...data,budget:Math.round(Number(data.budget)*100),category:item.category,landing:location.origin+'/?product='+item.id},cfg.platform);toast('广告已提交，请前往广告平台查看审核进度');},'提交审核');
 }
 const id=new URLSearchParams(location.search).get('product');const item=products.find(x=>x.id==id&&x.active);if(item)await detail(item);
}
start().catch(e=>toast(e.message));
