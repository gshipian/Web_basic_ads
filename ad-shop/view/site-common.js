/* Each website carries its own copy; no shared backend or database. */
window.Site = (() => {
  let config;
  const $ = id => document.getElementById(id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function api(method, path, data) {
    const response = await fetch('/api/' + path, {
      credentials: 'include',
      method,
      ...(data != null ? {headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)} : {})
    });
    if (response.status === 204) return null;
    const result = await response.json().catch(() => null);
    if (!result) throw Error('服务暂时无法响应，请稍后重试');
    if (!response.ok) throw Error(result.error || '请求失败，请稍后重试');
    return result;
  }
  function catalog() {
    return {shop:'products',news:'articles',feed:'posts',platform:'content'}[config.site];
  }
  function toast(message) {
    $('notice').textContent = message;
    $('notice').hidden = false;
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => $('notice').hidden = true, 4500);
  }
  const run = handler => async (...args) => { try { await handler(...args); } catch(error) { toast(error.message); } };
  function close() {
    if (!$('dialog').querySelector('form[aria-busy="true"]')) $('dialog').close();
  }
  function dialog(title, markup) {
    $('dialog-title').textContent = title;
    $('dialog-body').innerHTML = markup;
    if (!$('dialog').open) $('dialog').showModal();
  }
  const sections = new Map([
    ['数码', {key:'digital', summary:'发现实用的电子设备和数码生活灵感。'}],
    ['运动', {key:'sport', summary:'从日常锻炼到户外活动，找到适合自己的运动方式。'}],
    ['食品', {key:'food', summary:'逛逛日常餐桌上的食材、零食和新口味。'}],
    ['服饰', {key:'clothing', summary:'看看不同场景下的穿搭、衣物和配饰。'}],
    ['家居', {key:'home', summary:'寻找收纳、布置和日常起居的灵感。'}]
  ]);
  const categories = [...sections.keys()];
  const operationButtons = new Set([
    'login','register','logout','clear-search','explore','read-latest','refresh',
    'manage','create-ad','open-product-editor','new-content','new-ad','add-member'
  ]);
  const operationTabs = new Set(['overview','ads','slots','stats','members','profiles']);
  const resourceButtons = {
    product:'product-details', read:'read-content', rank:'ranking-content', edit:'edit-content',
    delete:'delete-content', slot:'edit-slot', review:'review-ad', toggle:'toggle-ad', editAd:'edit-ad'
  };
  const operationSelectors = [
    ['#personal-logout','logout'], ['.ad-cta','ad-details'], ['[data-member]','toggle-member'],
    ['[data-profile]','clear-profile'], ['summary','toggle-preview'], ['[data-clear-draft]','clear-draft'],
    ['[data-reveal]','reveal-password'], ['[data-preset]','budget-preset'], ['[data-back]','form-back'],
    ['[data-cancel]','form-cancel'], ['[data-alternate]','form-alternate'], ['#dialog-close','dialog']
  ];

  function reportOperation(type, target, id) {
    if (!config?.user) return;
    const event = {type, target};
    if (id != null && /^[1-9][0-9]{0,9}$/.test(String(id))) event.id = String(id);
    // Navigation may start immediately after the click. Keep the report independent of UI state.
    fetch('/api/ui-events', {
      method:'POST', mode:'same-origin', credentials:'same-origin', keepalive:true,
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(event)
    }).catch(() => {});
  }

  function confirmOperation(message, target, id) {
    const confirmed = window.confirm(message);
    reportOperation(confirmed ? 'confirm' : 'cancel', target, id);
    return confirmed;
  }

  function formOperation(form) {
    return form?.dataset.operation || (form?.id === 'search-form' ? 'search' : 'form');
  }

  function recordClick(event) {
    if (!event.isTrusted || !(event.target instanceof Element)) return;
    if (event.target.matches('#dialog')) {
      reportOperation('click', 'dialog');
      return;
    }
    const control = event.target.closest('a[href], button, summary');
    if (!control || control.disabled || (event.type === 'auxclick' && !control.matches('a[href]'))) return;
    if (control.type === 'submit' && control.form) return;
    if (control.matches('#categories a')) {
      const key = sections.get(control.dataset.category)?.key;
      reportOperation('click', key ? 'category-' + key : 'home');
      return;
    }
    if (operationTabs.has(control.dataset.tab)) {
      reportOperation('click', 'tab-' + control.dataset.tab);
      return;
    }
    for (const [key, target] of Object.entries(resourceButtons)) {
      if (control.dataset[key] != null) {
        reportOperation('click', target, control.dataset[key]);
        return;
      }
    }
    const namedTarget = operationSelectors.find(([selector]) => control.matches(selector))?.[1];
    const fallback = control.matches('a[href="/"]') ? 'home' : control.matches('a[href]') ? 'link' : 'button';
    reportOperation('click', operationButtons.has(control.id) ? control.id : namedTarget || fallback);
  }

  function startOperationLogging() {
    document.addEventListener('click', recordClick, true);
    document.addEventListener('auxclick', event => {
      if (event.button === 1) recordClick(event);
    }, true);
    document.addEventListener('submit', event => {
      if (event.isTrusted) reportOperation('submit', formOperation(event.target));
    }, true);
    document.addEventListener('change', event => {
      const control = event.target;
      if (event.isTrusted && control.form && control.id !== 'search') {
        reportOperation('change', formOperation(control.form));
      }
    }, true);
    let lastSearchReport = -Infinity;
    document.addEventListener('input', event => {
      if (!event.isTrusted || event.target.id !== 'search') return;
      const timestamp = performance.now();
      if (timestamp - lastSearchReport > 1000) reportOperation('change', 'search');
      lastSearchReport = timestamp;
    }, true);
    document.addEventListener('cancel', event => {
      if (event.isTrusted && event.target.id === 'dialog') reportOperation('cancel', 'dialog');
    }, true);
    const lastScroll = new WeakMap();
    document.addEventListener('scroll', event => {
      const target = event.target;
      if (!event.isTrusted || (target !== document && !(target instanceof Element))) return;
      const timestamp = performance.now();
      if (timestamp - (lastScroll.get(target) ?? -Infinity) > 1000) {
        reportOperation('scroll', target.closest?.('#dialog') ? 'dialog' : 'page');
      }
      lastScroll.set(target, timestamp);
    }, {capture:true, passive:true});
    window.addEventListener('pageshow', event => {
      if (event.persisted) reportPageView();
    });
  }

  function reportPageView() {
    const key = new URLSearchParams(location.search).get('category');
    const category = [...sections].find(([name, section]) => name === key || section.key === key)?.[1];
    reportOperation('view', category ? 'category-' + category.key : 'home');
  }

  const categoryOptions = value => value && !categories.includes(value) ? [value, ...categories] : categories;
  const phoneNumber = value => value.normalize('NFKC').replace(/[\s-]/g, '').replace(/^\+86/, '');
  const budgetField = {
    name:'budget', label:'总预算（元）', type:'number', min:0.11, max:21474836.47, step:0.01, value:10,
    hint:'最低 ¥0.11。每次有效曝光 ¥0.01，每次有效点击 ¥0.10。',
    presets:[10, 50, 100]
  };
  function fieldMarkup(field, prefix) {
    const {name, label, type, value, options, hint, count, presets, wide} = field;
    const id = `${prefix}-${name}`;
    const describedBy = [hint && `${id}-hint`, count && `${id}-count`, `${id}-error`].filter(Boolean).join(' ');
    const attrs = Object.entries({
      id, name, 'aria-describedby':describedBy, placeholder:field.placeholder, maxlength:field.maxLength,
      min:field.min, max:field.max, step:field.step, autocomplete:field.autocomplete, inputmode:field.inputmode,
      autocapitalize:field.autocapitalize, spellcheck:field.spellcheck, accept:field.accept
    }).filter(([, v]) => v != null).map(([key, v]) => ` ${key}="${escape(v)}"`).join('');
    const required = field.required === false || typeof field.required === 'function' ? '' : ' required';
    let control;
    if (options) {
      control = `<select${attrs}${required}>${options.map(option => {
        const key = option.value ?? option;
        return `<option value="${escape(key)}"${String(key) === String(value) ? ' selected' : ''}>${escape(option.label ?? option)}</option>`;
      }).join('')}</select>`;
    } else if (type === 'textarea') {
      control = `<textarea${attrs}${required} rows="${field.rows || 5}">${escape(value)}</textarea>`;
    } else {
      control = `<input${attrs}${required} type="${type || 'text'}" value="${escape(value)}">`;
      if (type === 'password') control = `<div class="field-password">${control}<button type="button" class="field-reveal" data-reveal="${name}" aria-controls="${id}" aria-pressed="false">显示</button></div>`;
    }
    return `<div class="form-field${wide || type === 'textarea' ? ' field-wide' : ''}" data-field="${name}">
      <label for="${id}"><span>${escape(label)} <small class="field-mark" data-field-mark>${required ? '必填' : '选填'}</small></span></label>
      ${control}
      ${presets ? `<div class="field-presets" aria-label="常用预算">${presets.map(amount => `<button type="button" data-preset="${amount}" data-for="${name}" aria-pressed="false">¥${amount}</button>`).join('')}</div>` : ''}
      ${hint || count ? `<div class="field-meta">${hint ? `<small id="${id}-hint">${escape(hint)}</small>` : ''}${count ? `<small id="${id}-count" data-count></small>` : ''}</div>` : ''}
      <small id="${id}-error" class="field-error" data-field-error hidden></small>
    </div>`;
  }
  function bindForm(element, fields, submit, options = {}) {
    const {label = '保存', review, onChange, onSuccess, message, onCancel, alternate} = options;
    const entries = element.querySelector('[data-entries]');
    const feedback = element.querySelector('[data-error]');
    const button = element.querySelector('[type="submit"]');
    const back = element.querySelector('[data-back]');
    const reviewPanel = element.querySelector('[data-review-panel]');
    const input = name => element.elements.namedItem(name);
    let reviewing = false;
    const normal = (field, value) => field.normalize ? field.normalize(value) : field.type === 'password' ? value : value.trim();
    const values = () => Object.fromEntries(fields.map(field => {
      const control = input(field.name);
      return [field.name, field.type === 'file' ? control.files[0] || null : normal(field, control.value)];
    }));
    const messageFor = (field, data) => {
      const control = input(field.name);
      const value = data[field.name];
      if (control.validity.badInput) return `请输入有效的${field.type === 'number' ? '数字' : '日期或时间'}`;
      if (!value) return control.required ? (field.options ? `请选择${field.label}` : `请填写${field.label}`) : '';
      if ((field.minLength && value.length < field.minLength) || (field.maxLength && value.length > field.maxLength)) {
        return field.minLength ? `${field.label}须为 ${field.minLength}–${field.maxLength} 个字符` : `${field.label}最多 ${field.maxLength} 个字符`;
      }
      if (control.validity.rangeUnderflow) return `${field.label}至少为 ${field.min}`;
      if (control.validity.rangeOverflow) return `${field.label}最多为 ${field.max}`;
      if (control.validity.stepMismatch) return field.type === 'number' ? '请输入符合要求的金额，最多保留两位小数' : '请选择有效的日期和时间';
      if (control.validity.typeMismatch) return '请输入有效的地址';
      return field.validate?.(value, data) || '';
    };
    function validate(field, data) {
      const control = input(field.name);
      const error = control.closest('[data-field]').querySelector('[data-field-error]');
      const message = messageFor(field, data);
      error.textContent = message;
      error.hidden = !message;
      if (message) control.setAttribute('aria-invalid', 'true');
      else control.removeAttribute('aria-invalid');
      return !message;
    }
    function update(changed) {
      onChange?.(values(), {changed, input, element});
      const data = values();
      for (const field of fields) {
        const control = input(field.name);
        const wrapper = control.closest('[data-field]');
        control.required = typeof field.required === 'function' ? field.required(data) : field.required !== false;
        wrapper.querySelector('[data-field-mark]').textContent = control.required ? '必填' : '选填';
        if (field.count) wrapper.querySelector('[data-count]').textContent = `${control.value.length} / ${field.maxLength}`;
        for (const preset of wrapper.querySelectorAll('[data-preset]')) {
          preset.setAttribute('aria-pressed', String(Number(control.value) === Number(preset.dataset.preset)));
        }
        if (control.hasAttribute('aria-invalid')) validate(field, data);
      }
    }
    function showReview(show) {
      reviewing = show;
      entries.hidden = show;
      back.hidden = !show;
      reviewPanel.hidden = !show;
      button.textContent = show ? label : '核对信息';
      if (show) {
        reviewPanel.innerHTML = review(values());
        reviewPanel.focus();
      } else {
        entries.querySelector('input, select, textarea')?.focus();
      }
    }
    element.addEventListener('input', event => {
      feedback.hidden = true;
      update(event.target.name);
    });
    element.addEventListener('focusout', event => {
      const field = fields.find(field => input(field.name) === event.target);
      if (field && (event.target.value || event.target.hasAttribute('aria-invalid'))) validate(field, values());
    });
    element.addEventListener('click', event => {
      const reveal = event.target.closest('[data-reveal]');
      const preset = event.target.closest('[data-preset]');
      if (reveal) {
        const control = input(reveal.dataset.reveal);
        const showing = control.type === 'password';
        control.type = showing ? 'text' : 'password';
        reveal.textContent = showing ? '隐藏' : '显示';
        reveal.setAttribute('aria-pressed', String(showing));
      }
      if (preset) {
        const control = input(preset.dataset.for);
        control.value = preset.dataset.preset;
        control.dispatchEvent(new Event('input', {bubbles:true}));
      }
    });
    if (back) back.onclick = () => { feedback.hidden = true; showReview(false); };
    element.querySelector('[data-cancel]')?.addEventListener('click', onCancel || close);
    element.querySelector('[data-alternate]')?.addEventListener('click', () => alternate.action(values()));
    element.onsubmit = async event => {
      event.preventDefault();
      if (element.getAttribute('aria-busy') === 'true') return;
      feedback.hidden = true;
      update();
      const data = values();
      const invalid = fields.filter(field => !validate(field, data));
      if (invalid.length) {
        if (reviewing) showReview(false);
        input(invalid[0].name).focus();
        return;
      }
      if (review && !reviewing) { showReview(true); return; }
      element.setAttribute('aria-busy', 'true');
      button.textContent = options.pending || '正在提交…';
      const controls = [...element.querySelectorAll('button')];
      const enabled = controls.filter(control => !control.disabled);
      enabled.forEach(control => control.disabled = true);
      entries.inert = true;
      let saved = false;
      try {
        await submit(data);
        saved = true;
      } catch (error) {
        feedback.textContent = error.message || '提交失败，请重试';
        feedback.hidden = false;
      } finally {
        element.removeAttribute('aria-busy');
        entries.inert = false;
        enabled.forEach(control => control.disabled = false);
        button.textContent = label;
      }
      if (!saved) { feedback.focus(); return; }
      if (element.closest('dialog')) close();
      if (message) toast(message);
      if (onSuccess) await run(onSuccess)();
    };
    update();
    return () => entries.querySelector('input, select, textarea')?.focus();
  }
  function formMarkup(id, fields, options) {
    const {sections, intro, preview, review, alternate, label = '保存', inline} = options;
    const render = group => group.map(field => fieldMarkup(field, id)).join('');
    return `<form id="${id}" class="site-form" novalidate>
      ${intro ? `<p class="form-intro">${escape(intro)}</p>` : ''}
      <div data-entries>
        ${sections ? sections.map(section => `<fieldset class="form-section"><legend>${escape(section.label)}</legend><div class="form-grid">${render(fields.filter(field => section.fields.includes(field.name)))}</div></fieldset>`).join('') : `<div class="form-grid">${render(fields)}</div>`}
        ${preview || ''}
      </div>
      ${review ? '<section class="form-review" data-review-panel tabindex="-1" hidden></section>' : ''}
      <p class="form-error" data-error role="alert" tabindex="-1" hidden></p>
      <div class="form-actions">
        ${inline ? '' : '<button type="button" data-cancel class="secondary">取消</button>'}
        ${review ? '<button type="button" data-back class="secondary" hidden>返回修改</button>' : ''}
        <button type="submit" class="primary">${escape(review ? '核对信息' : label)}</button>
      </div>
      ${alternate ? `<button type="button" class="form-alternate" data-alternate>${escape(alternate.label)}</button>` : ''}
    </form>`;
  }
  function form(title, fields, submit, options = {}) {
    dialog(title, formMarkup('edit-form', fields, options));
    const element = $('edit-form');
    if (options.operation) element.dataset.operation = options.operation;
    bindForm(element, fields, submit, options)();
  }
  function accountFields(create, username = '', admin = false) {
    const fields = [
      {name:'username',label:'本站账号',value:username,wide:!admin,autocomplete:admin ? 'off' : 'username',autocapitalize:'none',spellcheck:false,maxLength:60,
        placeholder:'输入本站账号',...(create ? {minLength:3,hint:'3–60 个字符',validate:v=>/[\u0000-\u001f\u007f-\u009f]/.test(v) ? '账号不能包含控制字符' : ''} : {})},
      {name:'password',label:admin ? '初始密码' : '密码',type:'password',wide:!admin,autocomplete:create ? 'new-password' : 'current-password',
        placeholder:'输入密码',maxLength:128,...(create ? {minLength:6,hint:'6–128 个字符'} : {})}
    ];
    if (create) fields.push({name:'phone',label:'手机号',type:'tel',wide:!admin,autocomplete:admin ? 'off' : 'tel',inputmode:'tel',
      placeholder:'例如 138 0000 0000', hint:'中国大陆 11 位号码，支持 +86。手机号用于关联同号账户的广告推荐。',
      normalize:phoneNumber,validate:v=>/^1[3-9][0-9]{9}$/.test(v) ? '' : '请输入有效的 11 位中国大陆手机号'});
    return fields;
  }
  const login = data => api('POST','session', {username:data.username,password:data.password});
  function accountForm(registering, username = '', notice = '') {
    const fields = accountFields(registering, username);
    if (registering) fields.push(
      {name:'confirmPassword',label:'确认密码',type:'password',autocomplete:'new-password',wide:true,maxLength:128,
       validate:(value,data)=>value===data.password ? '' : '两次密码不一致'},
      {name:'role',label:'注册角色',wide:true,value:'user',options:[{value:'user',label:'普通用户'},{value:'merchant',label:'商家（需要入驻审核）'}],
       hint:'选择商家后，审核通过前仍只能使用普通用户功能。'}
    );
    let needsLogin = false;
    form(registering ? '注册本站账号' : '登录本站', fields, async data => {
      if (registering) await api('POST','accounts', data);
      try { await login(data); }
      catch (error) {
        if (!registering) throw error;
        needsLogin = true;
        username = data.username;
      }
    }, {
      operation:registering ? 'form-register' : 'form-login',
      intro:notice || (registering ? '注册后使用本站账号和密码登录。' : '请输入你在当前网站注册的账号和密码。'),
      label:registering ? '注册并登录' : '登录',pending:registering ? '正在注册…' : '正在登录…',
      onSuccess:()=>needsLogin ? accountForm(false, username, '注册成功，请输入密码登录。') : location.reload(),
      alternate:{label:registering ? '已有账号？去登录' : '还没有账号？去注册',action:({username})=>{
        if (registering && $('platform-login-form')) {
          close();
          const control = $('platform-login-form').elements.username;
          control.value = username;
          control.focus();
        } else { accountForm(!registering, username); }
      }}
    });
  }
  function mountLogin(container) {
    const fields = accountFields(false);
    const options = {label:'登录',pending:'正在登录…',inline:true,onSuccess:()=>location.reload()};
    container.innerHTML = formMarkup('platform-login-form', fields, options);
    bindForm($('platform-login-form'), fields, login, options);
    $('platform-login-form').dataset.operation = 'form-login';
  }
  function thumbnail(category) { return '/assets/' + (sections.get(category)?.key || 'general') + '.svg'; }
  function openCategory() {
    const key = new URLSearchParams(location.search).get('category');
    const category = categories.find(name => sections.get(name).key === key || name === key) || '';
    for (const link of document.querySelectorAll('#categories [data-category]')) {
      if (link.dataset.category !== category) {
        link.classList.remove('active');
        link.removeAttribute('aria-current');
        continue;
      }
      link.classList.add('active');
      link.setAttribute('aria-current','page');
      if (!category) continue;
      const label = link.textContent.trim();
      $('category-hero').classList.add('category-hero');
      $('category-home-eyebrow').hidden = true;
      $('category-heading').textContent = label;
      $('category-summary').textContent = sections.get(category).summary;
      $('category-list-heading').textContent = $('category-list-heading').dataset.categoryLabel;
      $('category-art').src = thumbnail(category);
      $('category-art').alt = `${category}主题插图`;
      document.title = `${label} · ${document.title.split(' · ')[0]}`;
    }
    return category;
  }
  const text = {
    '数码':'从轻巧的设计到舒适的使用体验，发现让日常生活更从容的数码好物。',
    '运动':'走出门，给日常留一点运动的时间。从一双轻便的鞋开始，找到自己的节奏。',
    '食品':'忙碌的生活，也值得认真挑选。发现简单食材，留住日常的小小满足。'
  };
  function body(item) { return !item.body || item.body === '课堂演示内容，点击了解详情。' ? (text[item.category] || '发现新的生活灵感，关注每一个值得记录的细节。') : item.body; }
  async function init() {
    config = await api('GET','session');
    reportPageView();
    if ($('identity')) $('identity').textContent = config.user || '欢迎来访';
    for (const [id, registering] of [['login',false], ['register',true]]) {
      const button = $(id);
      if (button) {
        button.hidden = Boolean(config.user);
        button.onclick = () => accountForm(registering);
      }
    }
    if ($('logout')) { $('logout').hidden=!config.user; $('logout').onclick=run(async()=>{await api('DELETE','session');location.reload();}); }
    $('dialog-close').onclick=close;
    $('dialog').addEventListener('click',e=>{if(e.target===$('dialog') && !$('edit-form'))close();});
    $('dialog').addEventListener('cancel',e=>{if ($('dialog').querySelector('form[aria-busy="true"]')) e.preventDefault();});
    return config;
  }
  async function ad(container, site) {
    if (!config?.user) return;
    container.innerHTML = '<p class="muted">正在加载推荐…</p>';
    const creative = await api('POST','ad-deliveries',{site});
    if (!creative) {container.innerHTML='<p class="muted">暂时没有可展示的广告</p>';return;}
    container.innerHTML=`<div class="ad-label">广告 · 为你精选</div><img class="ad-picture" src="${thumbnail(creative.category)}" alt="${escape(creative.category)}商品插图"><div class="ad-copy"><span class="category">${escape(creative.category)}</span><h3>${escape(creative.title)}</h3><p>发现与你的兴趣相遇的好物。</p><button class="ad-cta">了解详情</button></div>`;
    container.querySelector('button').onclick=run(async()=>{
      await api('PUT','ad-deliveries/'+creative.delivery+'/click');
      location.href=creative.landing;
    });
    const observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){observer.disconnect();api('PUT','ad-deliveries/'+creative.delivery+'/impression').catch(e=>toast(e.message));}});
    observer.observe(container);
  }
  function bindSearch(render) {
    const search = $('search');
    const clear = $('clear-search');
    const refresh = () => { clear.hidden = !search.value; render(); };
    $('search-form').onsubmit = event => { event.preventDefault(); refresh(); };
    search.oninput = refresh;
    search.onsearch = refresh;
    clear.onclick = () => { search.value = ''; refresh(); search.focus(); };
    refresh();
  }
  function reviewSummary(rows, message) {
    return `<h3>核对投放信息</h3><dl>${rows.map(([label, value])=>`<div><dt>${escape(label)}</dt><dd>${escape(value)}</dd></div>`).join('')}</dl><p>${escape(message)}</p>`;
  }
  async function contentManager(reload, copy) {
    const items = await api('GET', catalog() + '?manage=1');
    const draftKey = `editor-draft:${config.site}:${config.user}`;
    function edit(item) {
      const original = {title:item ? copy.title?.(item) || item.title : '', category:item?.category || '', body:item ? body(item) : ''};
      let draft = null;
      if (!item) {
        try { draft = JSON.parse(sessionStorage.getItem(draftKey)); } catch {}
      }
      const initial = {...original, ...draft};
      const extras = (copy.fields?.(item) || []).map(field => ({...field,value:initial[field.name] ?? field.value}));
      const fields = [
        {name:'title',label:copy.titleLabel,value:initial.title,placeholder:copy.titlePlaceholder,maxLength:200,count:true,wide:true},
        {name:'category',label:copy.categoryLabel,value:initial.category,options:[{value:'',label:`请选择${copy.categoryLabel}`}, ...categoryOptions(initial.category)],wide:!item && !extras.length},
        ...(item ? [{name:'active',label:'状态',options:[{value:1,label:copy.active},{value:0,label:copy.inactive}],value:item.active}] : []),
        ...extras,
        {name:'body',label:copy.bodyLabel,type:'textarea',value:initial.body,placeholder:copy.bodyPlaceholder,hint:copy.bodyHint,maxLength:65535,count:true,rows:6,
          validate:value=>new TextEncoder().encode(value).length > 65535 ? '文字较长，请缩短正文后再提交' : ''}
      ];
      const draftFields = fields.filter(field => field.type !== 'file');
      const draftBar = item ? '' : `<div class="draft-bar"><small data-draft-status>${draft ? '已恢复草稿' : '填写后自动保存草稿'}</small><button type="button" class="form-alternate" data-clear-draft ${draft ? '' : 'hidden'}>放弃草稿</button></div>`;
      form(`${item ? '编辑' : copy.create}${copy.noun}`, fields, async data => {
        if (copy.prepare) data = await copy.prepare(data);
        if (item) {
          await api('PATCH',catalog()+'/'+item.id, {...data,
            title:data.title === original.title.trim() ? item.title : data.title,
            body:data.body === original.body.trim() ? item.body : data.body});
        } else { await api('POST',catalog(),data); }
        if (!item) { try { sessionStorage.removeItem(draftKey); } catch {} }
      }, {
        operation:item ? 'form-edit-content' : 'form-create-content',
        label:item ? '保存修改' : copy.publish, message:item ? '修改已保存' : copy.success,
        onSuccess:reload, onCancel:()=>{ list(); $('new-content').focus(); },
        preview:`${draftBar}<details class="editor-preview"><summary>${escape(copy.noun)}预览</summary><div class="preview-content"><span class="category" data-preview-category></span><strong data-preview-title></strong><p data-preview-body></p></div></details>`,
        onChange:(values, {changed,input,element})=>{
          element.querySelector('[data-preview-category]').textContent = values.category;
          element.querySelector('[data-preview-title]').textContent = values.title || `未命名${copy.noun}`;
          element.querySelector('[data-preview-body]').textContent = values.body || `填写${copy.bodyLabel}后可预览。`;
          if (item) return;
          const status = element.querySelector('[data-draft-status]');
          const clear = element.querySelector('[data-clear-draft]');
          clear.onclick = () => {
            if (!confirmOperation('放弃这份草稿？', 'clear-draft')) return;
            for (const field of fields) input(field.name).value = '';
            input('title').focus();
            input('title').dispatchEvent(new Event('input', {bubbles:true}));
          };
          if (!changed) return;
          const raw = Object.fromEntries(draftFields.map(field => [field.name, input(field.name).value]));
          const hasDraft = Object.values(raw).some(value=>value.trim());
          try {
            if (hasDraft) sessionStorage.setItem(draftKey, JSON.stringify(raw));
            else sessionStorage.removeItem(draftKey);
            clear.hidden = !hasDraft;
            status.textContent = hasDraft ? '草稿已保存于当前标签页' : '填写后自动保存草稿';
          } catch { status.textContent = '当前浏览器无法自动保存草稿'; }
        }
      });
    }
    function list() {
      dialog(`${copy.noun}管理`,`<button id="new-content" class="primary">${escape(copy.create + copy.noun)}</button><div class="manage-list">${items.map(item=>`<div class="manage-row"><div><strong>${escape(copy.title?.(item) || item.title)}</strong><small>${escape(item.category)} · ${escape(item.active ? copy.active : copy.inactive)}</small></div><button data-edit="${item.id}" class="secondary">编辑</button><button data-delete="${item.id}" class="secondary">删除</button></div>`).join('') || `<p class="muted">暂时没有${escape(copy.noun)}。</p>`}</div>`);
      $('new-content').onclick=()=>edit();
      $('dialog-body').querySelectorAll('[data-edit]').forEach(button=>button.onclick=()=>edit(items.find(item=>String(item.id) === button.dataset.edit)));
      $('dialog-body').querySelectorAll('[data-delete]').forEach(button=>button.onclick=run(async()=>{
        if (!confirmOperation(`确认删除这条${copy.noun}？`, 'delete-content', button.dataset.delete)) return;
        await api('DELETE',catalog()+'/'+button.dataset.delete);
        close();
        await reload();
      }));
    }
    list();
  }
  startOperationLogging();
  return {$, escape, api, toast, run, init, form, dialog, close, thumbnail, body, ad, contentManager,
    bindSearch, mountLogin, accountFields, categoryOptions, openCategory, budgetField, reviewSummary,
    confirmOperation, reportOperation, get config(){return config;}};
})();
