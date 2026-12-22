import {spawn} from 'node:child_process';
import {mkdtemp,readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import assert from 'node:assert/strict';
if(process.env.AD_TEST_ISOLATED!=='1') throw Error('Use isolated test instance');
const base=Number(process.env.AD_TEST_BASE_PORT);
const url='http://127.0.0.1:'+base+'/';
const profile=await mkdtemp(join(tmpdir(),'shop-browser-'));
const browser=spawn(process.env.CHROME_EXE||'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
 ['--headless=new','--remote-debugging-port=0','--user-data-dir='+profile,'--no-first-run','--disable-gpu','--window-size=1440,1000','about:blank'],{windowsHide:true,stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let socket;
async function wait(fn,label){
 for(let i=0;i<100;i++){try{const v=await fn();if(v)return v;}catch(e){} await sleep(150);}
 throw Error('Timeout: '+label);
}
try{
 const active=await wait(()=>readFile(join(profile,'DevToolsActivePort'),'utf8'),'Chrome CDP');
 const port=active.split(/\r?\n/)[0];
 const pages=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
 const page=pages.find(p=>p.type==='page');
 socket=new WebSocket(page.webSocketDebuggerUrl);
 await new Promise((resolve,reject)=>{socket.addEventListener('open',resolve,{once:true});socket.addEventListener('error',reject,{once:true});});
 let seq=0;const pending=new Map();
 socket.addEventListener('message',event=>{const msg=JSON.parse(event.data);const p=pending.get(msg.id);if(p){pending.delete(msg.id);msg.error?p.reject(Error(JSON.stringify(msg.error))):p.resolve(msg.result);}});
 const send=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});socket.send(JSON.stringify({id,method,params}));});
 const evaluate=async expression=>{
  const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});
  if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);
  return r.result.value;
 };
 const visible=sel=>evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});return Boolean(e&&e.getClientRects().length)})()`);
 const until=sel=>wait(()=>visible(sel),sel);
 const click=async sel=>{await until(sel);await evaluate(`document.querySelector(${JSON.stringify(sel)}).click()`);};
 const fill=async (name,val)=>{
  const sel='#edit-form [name="'+name+'"]';await until(sel);
  await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});e.focus();e.value=${JSON.stringify(val)};e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));e.blur()})()`);
 };
 const submit=()=>click('#edit-form button[type=submit]');
 const login=async (selector,username,password)=>{
  await click(selector);await fill('username',username);await fill('password',password);await submit();
 };
 await send('Page.enable');await send('Page.navigate',{url});
 await until('#register');await click('#register');
 const name='browser-'+Date.now().toString(36),phone='197'+String(Date.now()%100000000).padStart(8,'0');
 await fill('username',name);await fill('password','test1234');await fill('phone',phone);await fill('confirmPassword','test1234');await fill('role','merchant');await submit();
 await until('#merchant-status');assert.equal(await visible('#manage'),false);
 await click('#merchant-status');await wait(()=>evaluate("document.querySelector('#dialog-body').innerText.includes('待审核')"),'pending status');
 await click('#dialog-close');await click('#logout');await until('#admin-login');
 console.log('PASS B01 merchant registration form, pending status and hidden merchant functions');
 await login('#admin-login','shop-admin','demo123');await until('#admin-workspace');await until('#admin-search');
 await evaluate(`(()=>{const e=document.querySelector('#admin-search');e.value=${JSON.stringify(name)};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);
 await until('[data-review][data-state=approved]');
 if(process.env.AD_BROWSER_SCREENSHOT){
  const shot=await send('Page.captureScreenshot',{format:'png'});await writeFile(process.env.AD_BROWSER_SCREENSHOT,Buffer.from(shot.data,'base64'));
 }
 await click('[data-review][data-state=approved]');await fill('reason','browser approved');await submit();
 await wait(()=>evaluate("document.querySelector('#admin-results').innerText.includes('审核通过')"),'review result');
 await click('#tab-accounts');await wait(()=>evaluate("document.querySelector('#admin-results').innerText.includes('商家')"),'accounts view');
 console.log('PASS B02 administrator login, dashboard, search, approve and account tab');
 await click('#logout');await until('#login');await login('#login',name,'test1234');
 await until('#manage');await until('#create-ad');await until('#advertiser-link');await click('#merchant-status');
 await wait(()=>evaluate("document.querySelector('#dialog-body').innerText.includes('审核通过')"),'approved status');
 await click('#dialog-close');await click('#advertiser-link');await until('#edit-form [name=password]');
 assert.match(await evaluate("document.querySelector('#dialog-body').innerText"),/独立|星投/);
 console.log('PASS B03 approved merchant role, product and advertising controls, advertiser binding form');
} finally {socket?.close();browser.kill();}
