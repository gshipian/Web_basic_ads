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
async function start(){
 category=Site.openCategory();
 const cfg=await Site.init();await reload();
 Site.bindSearch(render);
 $('explore').onclick=()=>$('products').scrollIntoView({behavior:'smooth'});
 if(cfg.role==='merchant'){
  $('manage').hidden=false;$('create-ad').hidden=false;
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
