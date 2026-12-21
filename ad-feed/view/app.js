const { $,escape:esc,api,toast,run,body,thumbnail }=Site;
let items=[],category='';
const titles={'数码':'戴上耳机，让通勤变成自己的时间','运动':'出门跑一跑，是和自己相处的好方式','食品':'给忙碌的下午，留一份简单的小满足'};
const authors={'数码':'数码生活家','运动':'慢跑日记','食品':'一口好生活'};
const title=item=>item.title===item.category+'生活新发现'?titles[item.category]||item.title:item.title;
const editor = {
  noun:'手记', create:'发布', publish:'发布手记', success:'手记已发布', active:'已发布', inactive:'已下架', title,
  titleLabel:'手记标题', titlePlaceholder:'例如 周末慢跑遇到的一段好风景', categoryLabel:'话题',
  bodyLabel:'手记正文', bodyPlaceholder:'分享你的经历、发现或实用心得。', bodyHint:'可以分段填写，预览会保留换行。'
};
function render(){const slot=$('ad');slot.remove();const query=$('search').value.trim().toLowerCase();const rows=items.filter(x=>x.active&&(!category||x.category===category)&&(!query||(title(x)+body(x)+x.category).toLowerCase().includes(query)));$('count').textContent=rows.length+' 篇手记';$('content').innerHTML=rows.map(item=>`<article class="note-card"><img class="note-image" src="${thumbnail(item.category)}" alt="${esc(item.category)}生活插图"><div class="note-content"><span class="category">#${esc(item.category)}日常</span><h3>${esc(title(item))}</h3><p>${esc(body(item))}</p><div class="note-footer"><span class="note-author"><b>${esc(item.category.slice(0,1))}</b>${esc(authors[item.category]||'拾野生活志')}</span><button data-read="${item.id}">阅读手记</button></div></div></article>`).join('')||'<p class="empty">该话题暂无符合条件的手记。</p>';slot.hidden=!Site.config.user;$('content').insertBefore(slot,$('content').children[1]||null);document.querySelectorAll('[data-read]').forEach(button=>button.onclick=()=>{const item=items.find(x=>x.id==button.dataset.read);Site.dialog(title(item),`<span class="category">#${esc(item.category)}日常</span><h2>${esc(title(item))}</h2><img class="note-image" src="${thumbnail(item.category)}" alt="主题插图"><p class="published-copy">${esc(body(item))}</p>`);});}
async function reload(){items=await api('GET','posts');render();}
async function start() {
  category=Site.openCategory();
  const cfg=await Site.init();
  await reload();
  Site.bindSearch(render);
  if (cfg.role==='publisher' && cfg.user==='feed') {
    $('manage').hidden=false;
    $('manage').onclick=run(()=>Site.contentManager(reload,editor));
  }
  if (cfg.user) {
    $('refresh').onclick=run(()=>Site.ad($('creative'),'feed'));
    await Site.ad($('creative'),'feed');
  }
}
start().catch(e=>toast(e.message));
