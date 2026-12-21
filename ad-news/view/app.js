const { $,escape:esc,api,run,toast,body,thumbnail }=Site;
let items=[],category='';
const headlines={'数码':'挑选无线耳机，哪些体验值得关注？','运动':'从城市慢跑开始，找到自己的运动节奏','食品':'日常食品选购，包装标签里还有哪些信息？'};
const title=item=>item.title===item.category+'生活新发现'?headlines[item.category]||item.title:item.title;
const editor = {
  noun:'资讯', create:'发布', publish:'发布资讯', success:'资讯已发布', active:'已发布', inactive:'已下架', title,
  titleLabel:'资讯标题', titlePlaceholder:'用一句话说清报道的核心', categoryLabel:'资讯栏目',
  bodyLabel:'正文', bodyPlaceholder:'先写出关键信息，再补充事件背景和细节。', bodyHint:'可以分段填写，预览会保留换行。'
};
function read(item){Site.dialog(title(item),`<span class="category">${esc(item.category)} · 知澜生活观察</span><h2>${esc(title(item))}</h2><p class="news-detail published-copy">${esc(body(item))}</p><p class="muted">让好奇心成为日常的一部分。阅读、思考，发现自己的答案。</p>`);}
function render(){const query=$('search').value.trim().toLowerCase();const rows=items.filter(item=>item.active&&(!category||item.category===category)&&(!query||(title(item)+item.category+body(item)).toLowerCase().includes(query)));$('count').textContent=rows.length+' 篇内容';$('content').innerHTML=rows.map(item=>`<article class="news-article"><img src="${thumbnail(item.category)}" alt="${esc(item.category)}主题插图"><div><span class="category">${esc(item.category)} / 生活观察</span><h3>${esc(title(item))}</h3><p>${esc(body(item))}</p><button data-read="${item.id}">阅读全文</button></div></article>`).join('')||'<p class="empty">该栏目暂无符合条件的资讯。</p>';document.querySelectorAll('[data-read]').forEach(button=>button.onclick=()=>read(items.find(x=>x.id==button.dataset.read)));}
async function reload(){items=await api('GET','articles');render();$('ranking').innerHTML=items.filter(x=>x.active&&(!category||x.category===category)).slice(0,3).map((item,i)=>`<button class="ranking-item" data-rank="${item.id}"><b>${i+1}</b><span>${esc(title(item))}</span></button>`).join('')||'<p class="muted">该栏目暂无热读资讯。</p>';document.querySelectorAll('[data-rank]').forEach(button=>button.onclick=()=>read(items.find(x=>x.id==button.dataset.rank)));}
async function start() {
  category=Site.openCategory();
  const cfg=await Site.init();
  $('date').textContent=new Date().toLocaleDateString('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'long'});
  await reload();
  Site.bindSearch(render);
  $('read-latest').onclick=()=>$('content').scrollIntoView({behavior:'smooth'});
  if (cfg.role==='publisher' && cfg.user==='news') {
    $('manage').hidden=false;
    $('manage').onclick=run(()=>Site.contentManager(reload,editor));
  }
  if (cfg.user) {
    $('creative').closest('.news-ad').hidden=false;
    $('refresh').onclick=run(()=>Site.ad($('creative'),'news'));
    await Site.ad($('creative'),'news');
  }
}
start().catch(e=>toast(e.message));
