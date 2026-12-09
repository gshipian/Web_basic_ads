/* Each website carries its own copy; no shared backend or database. */
window.Site = (() => {
  let config;
  const $ = id => document.getElementById(id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function api(path, data, base = '') {
    if (base && config?.user) {
      const [action, query] = path.split('?');
      data = {...Object.fromEntries(new URLSearchParams(query || '')), ...(data || {}), action};
      path = 'relay'; base = '';
    } else if (base) {
      if (data) data = {...data, anonymous: 1};
      else path += (path.includes('?') ? '&' : '?') + 'anonymous=1';
    }
    const response = await fetch(base + '/api/' + path, {
      credentials: 'include',
      ...(data ? {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body:new URLSearchParams(data)} : {})
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || '请求失败，请稍后重试');
    return result;
  }
  function toast(message) {
    $('notice').textContent = message;
    $('notice').hidden = false;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => $('notice').hidden = true, 4500);
  }
  const run = handler => async (...args) => { try { await handler(...args); } catch(error) { toast(error.message); } };
  function close() { $('dialog').close(); }
  function dialog(title, markup) {
    $('dialog-title').textContent = title;
    $('dialog-body').innerHTML = markup;
    $('dialog').showModal();
  }
  function form(title, fields, submit, label = '保存') {
    dialog(title, `<form id="edit-form">${fields.map(f => `<label>${escape(f.label)}${f.options ? `<select name="${f.name}">${f.options.map(o => `<option value="${escape(o.value ?? o)}" ${(o.value ?? o)==f.value?'selected':''}>${escape(o.label ?? o)}</option>`).join('')}</select>` : f.type === 'textarea' ? `<textarea name="${f.name}" ${f.required === false?'':'required'}>${escape(f.value)}</textarea>` : `<input name="${f.name}" type="${f.type || 'text'}" value="${escape(f.value)}" ${f.required === false?'':'required'} ${f.min!==undefined?`min="${f.min}"`:''} ${f.step?`step="${f.step}"`:''}>`}</label>`).join('')}<p id="form-error" role="alert"></p><div class="dialog-actions"><button type="button" id="cancel-form" class="secondary">取消</button><button type="submit" class="primary">${escape(label)}</button></div></form>`);
    $('cancel-form').onclick = close;
    $('edit-form').onsubmit = async event => {
      event.preventDefault(); const button=event.submitter;button.disabled=true;
      try { await submit(Object.fromEntries(new FormData(event.currentTarget))); close(); toast('操作已完成'); }
      catch(error) { $('form-error').textContent=error.message; }
      finally {button.disabled=false;}
    };
  }
  function accountForm(registering) {
    const fields = [
      {name:'username',label:'本站账号'},
      {name:'password',label:'密码',type:'password'}
    ];
    if (registering) fields.push({
      name:'phone',label:'手机号（11 位；用于跨站广告匹配，暂不验证）',type:'tel'
    });
    form(registering ? '注册本站账号' : '登录本站', fields, async data => {
      if (registering) {
        await api('register', data);
        await api('login', {username:data.username,password:data.password});
      } else {
        await api('login', data);
      }
      location.reload();
    }, registering ? '注册并登录' : '登录');
  }
  function thumbnail(category) { return '/assets/' + ({'数码':'digital','运动':'sport','食品':'food'}[category] || 'digital') + '.svg'; }
  const text = {
    '数码':'从轻巧的设计到舒适的使用体验，发现让日常生活更从容的数码好物。',
    '运动':'走出门，给日常留一点运动的时间。从一双轻便的鞋开始，找到自己的节奏。',
    '食品':'忙碌的生活，也值得认真挑选。发现简单食材，留住日常的小小满足。'
  };
  function body(item) { return !item.body || /课堂|课程|演示|测试内容/.test(item.body) ? (text[item.category] || '发现新的生活灵感，关注每一个值得记录的细节。') : item.body; }
  async function init() {
    config = await api('config');
    if ($('identity')) $('identity').textContent = config.user || '欢迎来访';
    for (const [id, registering] of [['login',false], ['register',true]]) {
      const button = $(id);
      if (button) {
        button.hidden = Boolean(config.user);
        button.onclick = () => accountForm(registering);
      }
    }
    if ($('logout')) { $('logout').hidden=!config.user; $('logout').onclick=run(async()=>{await api('logout',{});location.reload();}); }
    $('dialog-close').onclick=close;
    $('dialog').addEventListener('click',e=>{if(e.target===$('dialog'))close();});
    return config;
  }
  async function ad(container, site) {
    container.innerHTML = '<p class="muted">正在加载推荐…</p>';
    const creative = await api('ad?site='+site, null, config.platform);
    if (creative.empty) {container.innerHTML='<p class="muted">暂时没有可展示的广告</p>';return;}
    container.innerHTML=`<div class="ad-label">广告 · 为你精选</div><img class="ad-picture" src="${thumbnail(creative.category)}" alt="${escape(creative.category)}商品插图"><div class="ad-copy"><span class="category">${escape(creative.category)}</span><h3>${escape(creative.title)}</h3><p>发现与你的兴趣相遇的好物。</p><button class="ad-cta">了解详情</button></div>`;
    container.querySelector('button').onclick=run(async()=>{
      await api('event',{id:creative.delivery,type:'click'},config.platform);
      location.href=creative.landing;
    });
    const observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){observer.disconnect();api('event',{id:creative.delivery,type:'view'},config.platform).catch(e=>toast(e.message));}});
    observer.observe(container);
  }
  function contentManager(items, reload) {
    const fields=item=>[
      {name:'title',label:'标题',value:item?.title || ''},
      {name:'category',label:'分类',value:item?.category || '数码',options:['数码','运动','食品','服饰','家居']},
      {name:'body',label:'内容介绍',type:'textarea',value:item ? body(item) : ''}
    ];
    function list() {
      dialog('内容管理',`<button id="new-content" class="primary">新增内容</button><div class="manage-list">${items.map(item=>`<div class="manage-row"><div><strong>${escape(item.title)}</strong><small>${escape(item.category)} · ${item.active?'已上架':'已下架'}</small></div><button data-edit="${item.id}" class="secondary">编辑</button><button data-delete="${item.id}" class="secondary">删除</button></div>`).join('')}</div>`);
      $('new-content').onclick=()=>form('新增内容',fields(),async data=>{await api('content-save',data);await reload();});
      document.querySelectorAll('[data-edit]').forEach(button=>button.onclick=()=>{
        const item=items.find(x=>x.id==button.dataset.edit);
        form('编辑内容',[...fields(item),{name:'active',label:'状态',options:[{value:1,label:'上架'},{value:0,label:'下架'}],value:item.active}],async data=>{await api('content-edit',{...data,id:item.id});await reload();});
      });
      document.querySelectorAll('[data-delete]').forEach(button=>button.onclick=run(async()=>{if(confirm('确认删除这条内容？')){await api('content-delete',{id:button.dataset.delete});close();await reload();}}));
    }
    list();
  }
  return {$, escape, api, toast, run, init, form, dialog, close, thumbnail, body, ad, contentManager, get config(){return config;}};
})();
