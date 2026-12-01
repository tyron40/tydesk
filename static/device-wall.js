/* ZDesk multi-device wall. Each tile has its own stream and input queue. */
(()=>{
'use strict';
const deviceList=document.getElementById('devices'), dashboard=document.getElementById('dashboard');
const grid=document.createElement('div');grid.id='wallDevices';grid.className='grid wall-grid';
if(!grid||!dashboard)return;
const bar=document.createElement('div');
bar.className='row wall-toolbar';
bar.innerHTML='<div class="wall-heading"><strong>Mirrored Devices</strong><span class="wall-brand">ZDesk</span></div><div class="wall-tabs" role="group" aria-label="Device type"><button type="button" data-kind="phones" aria-pressed="true">Phones</button><button type="button" data-kind="computers" aria-pressed="false">Computers</button><button type="button" data-kind="all" aria-pressed="false">All</button></div><input id="wallSearch" type="search" aria-label="Search devices" placeholder="Search devices…"><label>Columns <select id="wallCols"><option value="auto">Auto</option><option value="1">1</option><option value="2">2</option><option value="3">3</option><option value="4">4</option><option value="5">5</option><option value="6">6</option></select></label><label>Screen size <select id="wallSize"><option value="compact">Compact</option><option value="fit" selected>Fit</option><option value="large">Large</option></select></label><label><input id="wallLive" type="checkbox"> Live previews</label><button class="secondary" id="wallRefresh" type="button">Refresh</button><button type="button" id="wallPage" class="secondary">Open device wall</button><button type="button" id="wallLock" class="secondary" hidden>Lock</button><span id="wallInfo" class="muted" role="status"></span>';
deviceList.before(bar);bar.after(grid);grid.hidden=true;
const css=document.createElement('style');
css.textContent=`
body.wall-page>header{display:none}
body.wall-page main.wrap{max-width:none;width:100%;padding:8px max(8px,env(safe-area-inset-right)) max(8px,env(safe-area-inset-bottom)) max(8px,env(safe-area-inset-left))}
body.wall-page main.wrap> :not(#dashboard):not(#notice){display:none!important}
body.wall-page #dashboard> :not(.wall-toolbar):not(#wallDevices):not(#viewer){display:none!important}
body.wall-page .wall-toolbar{position:sticky;top:0;z-index:5;background:#0d1420;padding:8px 0;margin:0 0 8px}
body.wall-page #wallDevices{gap:10px;--wall-preview-height:min(420px,55dvh)}
body.wall-page #wallDevices[data-size="compact"]{--wall-preview-height:min(300px,38dvh)}
body.wall-page #wallDevices[data-size="large"]{--wall-preview-height:min(650px,72dvh)}
body.wall-page #wallDevices .device{width:100%;max-width:420px;justify-self:center;padding:10px}
body.wall-page #wallDevices .device h3{font-size:14px;margin:0 0 6px;overflow-wrap:anywhere}
body.wall-page #wallDevices .device>button{font-size:12px;padding:6px 9px}
body.wall-page #wallDevices .wall-preview{width:100%;height:auto;max-height:var(--wall-preview-height);object-fit:contain;margin:0 auto}
body.wall-page #wallDevices .wall-preview.phone-preview{width:min(100%,var(--phone-preview-width,210px));aspect-ratio:9/19}
body.wall-page #wallDevices .wall-status{overflow-wrap:anywhere;margin:4px 0}
@media(max-width:650px){body.wall-page #wallDevices .device{padding:7px}body.wall-page #wallDevices .device>button{padding:6px;font-size:11px}}
body.wall-page #viewer:not([hidden]){position:fixed;inset:0;z-index:20;margin:0;overflow:auto;border-radius:0;background:#0d1420}
body.wall-page #notice{position:sticky;bottom:0;background:#0d1420;margin:4px 0;z-index:6}
body.wall-page #notice:empty{display:none}
body.wall-page #wallLive,body.wall-page label:has(> #wallLive){display:none}
.wall-toolbar{margin:18px 0}.wall-toolbar label{display:flex;align-items:center;gap:8px;margin:0}
#wallDevices.wall-grid{grid-template-columns:repeat(var(--wall-columns,auto-fit),minmax(min(100%,290px),1fr));align-items:start}
#wallDevices.wall-grid .device{padding:12px;min-width:0;overflow:hidden}
.wall-preview{width:100%;aspect-ratio:16/10;object-fit:contain;background:#070e18;border-radius:9px;display:block;touch-action:none;user-select:none;-webkit-user-select:none}
.wall-preview[hidden],#wallDevices [hidden]{display:none!important}
#wallDevices button{min-height:44px}
#wallDevices #mirrorPicker label{white-space:normal;overflow-wrap:anywhere}
.wall-preview:focus-visible{outline:2px solid #48dfbd}
.wall-status{font-size:12px;min-height:18px;color:#9cacc1}
@media(max-width:650px){#wallDevices.wall-grid{grid-template-columns:repeat(var(--wall-columns,auto-fit),minmax(0,1fr))}#wallDevices.wall-grid .device .row{gap:6px}#wallDevices.wall-grid .device button{font-size:12px;padding:7px}}
`;
css.textContent+=`
body.wall-page{background:#091321}
body.wall-page main.wrap{box-sizing:border-box;padding:16px 24px}
.wall-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;width:100%}
.wall-heading strong{font-size:25px;letter-spacing:-.5px}
.wall-brand{color:#38bdf8;font-weight:800}
.wall-tabs{display:flex;gap:6px;align-items:center}
.wall-tabs button{background:transparent;color:#b8c7da;border:0;border-bottom:3px solid transparent;border-radius:0;min-height:44px}
.wall-tabs button[aria-pressed="true"]{color:#eaf7ff;border-color:#0ea5e9}
#wallSearch{width:min(230px,100%);min-width:120px;margin:0}
body.wall-page .wall-toolbar{gap:10px;border-bottom:1px solid #27374b;background:#091321;padding-bottom:12px}
body.wall-page #wallDevices{gap:16px;--wall-preview-height:min(320px,calc((100dvh - 250px)/2))}
body.wall-page #wallDevices[data-size="compact"]{--wall-preview-height:min(240px,32dvh)}
body.wall-page #wallDevices[data-size="large"]{--wall-preview-height:min(520px,65dvh)}
body.wall-page #wallDevices .device{box-sizing:border-box;max-width:none;background:linear-gradient(145deg,#142033,#0d1828);border:1px solid #27384c;border-radius:12px;display:flex;flex-direction:column;align-items:center;gap:6px;position:relative;overflow:visible;padding:12px}
body.wall-page #wallDevices .device.is-master{border-color:#0ea5e9;box-shadow:0 0 0 1px #0ea5e9}
.wall-card-head{display:flex;align-items:center;gap:8px;width:100%;min-width:0}
.wall-card-head h3{flex:1;min-width:0;margin:0!important}
.wall-dot{width:9px;height:9px;background:#55dc79;border-radius:50%;flex:none}
.wall-card-head button{padding:0 10px;min-height:44px;background:transparent;border:0;color:#c4d2e4;font-size:20px}
body.wall-page #wallDevices .wall-preview{min-height:0;max-height:max(110px,var(--wall-preview-height));border:1px solid #30415a;box-shadow:0 3px 12px #0005;box-sizing:border-box}
body.wall-page #wallDevices .wall-preview.phone-preview{width:min(100%,var(--phone-preview-width,150px));border-radius:10px}
.wall-card-actions{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;width:100%}
.wall-card-actions button{font-size:12px;padding:7px 14px;border:1px solid #40566e;background:#14263a;color:#e4effc}
.is-master .wall-card-actions button:first-child{background:#087fc5;border-color:#38bdf8}
.wall-picker-host{width:100%}
.wall-picker-host:empty{display:none}
@media(min-width:900px){body.wall-page .wall-picker-host:has(#mirrorPicker:not([hidden])){position:absolute;bottom:48px;left:8px;width:min(280px,calc(100vw - 48px));z-index:4;filter:drop-shadow(0 8px 18px #0009)}body.wall-page .device:has(#mirrorPicker:not([hidden])){z-index:4}}
body.wall-page #wallDevices .device .muted{font-size:11px;margin:0!important}
body.wall-page #wallDevices .device .wall-card-actions button{min-height:44px}
body.wall-page #wallDevices .wall-status{font-size:11px;text-align:center;min-height:0;margin:0}
body.wall-page #wallDevices .wall-status.is-live{display:none}
@media(max-width:650px){body.wall-page main.wrap{padding:8px}body.wall-page #wallDevices{gap:8px}body.wall-page #wallDevices .device{padding:7px}.wall-heading strong{font-size:21px}}
`;document.head.append(css);
grid.classList.add('wall-grid');
const size=bar.querySelector('#wallSize'),cols=bar.querySelector('#wallCols'),toggle=bar.querySelector('#wallLive'),info=bar.querySelector('#wallInfo');
let tiles=new Map(),epoch=0,active=false,observer=null,refreshing=false,pollCursor=0,wallPage=false,previousToggle=false;
const bulkButton=document.createElement('button');bulkButton.type='button';bulkButton.className='secondary';bulkButton.textContent='Network health test';bar.append(bulkButton);
const bulkPanel=document.createElement('section');bulkPanel.hidden=true;bulkPanel.style.cssText='width:100%;padding:12px;border:1px solid #35465c;border-radius:8px;color:inherit';bar.append(bulkPanel);
let bulkRun=null;
function closeBulk(){if(bulkRun)bulkRun.abort();bulkPanel.hidden=true;bulkPanel.replaceChildren();}
function showBulk(){if(bulkRun)bulkRun.abort();bulkPanel.replaceChildren();bulkPanel.hidden=false;
 const title=document.createElement('strong');title.textContent='Mirroring connection health · '+wallKind;bulkPanel.append(title);
 const note=document.createElement('p');note.textContent='Checks live frame delivery from each selected device through ZDesk. This is not a proxy exit-IP, geographic or device-originated TLS test.';bulkPanel.append(note);
 const entries=[...tiles.values()].filter(t=>t.device.online&&(wallKind==='all'||kindOf(t.device)===wallKind));
 const rows=[];const list=document.createElement('div');list.style.cssText='display:flex;flex-wrap:wrap;gap:10px';bulkPanel.append(list);
 for(const tile of entries){const label=document.createElement('label');label.style.cssText='display:flex;align-items:center;gap:6px';const cb=document.createElement('input');cb.type='checkbox';cb.checked=true;label.append(cb,document.createTextNode(tile.device.name));list.append(label);rows.push({tile,cb});}
 const button=(name,fn)=>{const b=document.createElement('button');b.type='button';b.className='secondary';b.textContent=name;b.onclick=fn;bulkPanel.append(b);return b;};
 button('Select all',()=>rows.forEach(x=>x.cb.checked=true));button('Clear',()=>rows.forEach(x=>x.cb.checked=false));
 const run=button('Run selected health tests',async()=>{if(bulkRun||!credentials())return;const chosen=rows.filter(x=>x.cb.checked);if(!chosen.length){summary.textContent='Select at least one device.';return;}const controller=new AbortController();bulkRun=controller;run.disabled=true;let index=0,done=0,ok=0;summary.textContent='Checking '+chosen.length+' devices…';
 async function worker(){while(!controller.signal.aborted&&credentials()&&index<chosen.length){const {tile}=chosen[index++];const result=tile.healthResult;result.hidden=false;result.textContent='Checking frame delivery…';const start=performance.now();const local=new AbortController();const cancel=()=>local.abort();controller.signal.addEventListener('abort',cancel,{once:true});const timeout=setTimeout(cancel,7000);try{const response=await fetch('/api/devices/'+encodeURIComponent(tile.device.id)+'/frame',{headers:{Authorization:'Bearer '+password},cache:'no-store',signal:local.signal});if(!response.ok)throw Error('Frame unavailable');const bytes=(await response.arrayBuffer()).byteLength;if(!bytes)throw Error('Empty frame');if(!controller.signal.aborted){ok++;result.textContent='Frame reachable · '+Math.round(performance.now()-start)+' ms · '+Math.round(bytes/1024)+' KB';}}catch(e){result.textContent=controller.signal.aborted?'Health test cancelled':'Frame delivery unavailable or timed out';}finally{clearTimeout(timeout);controller.signal.removeEventListener('abort',cancel);done++;summary.textContent=done+'/'+chosen.length+' checked · '+ok+' reachable';}}}
 try{await Promise.all(Array.from({length:Math.min(3,chosen.length)},worker));}finally{if(bulkRun===controller)bulkRun=null;run.disabled=false;if(controller.signal.aborted)summary.textContent+=' · cancelled';}
 });button('Collect local proxy reports',async()=>{
 if(!credentials()||bulkRun)return;
 const chosen=rows.filter(x=>x.cb.checked);
 if(!chosen.length||chosen.length>14){summary.textContent='Select 1–14 devices.';return;}
 const controller=new AbortController();bulkRun=controller;let key=null;
 const headers={Authorization:'Bearer '+password,'Content-Type':'application/json'};
 try{
 const response=await fetch('/api/privacy-batches',{method:'POST',headers,body:JSON.stringify({device_ids:chosen.map(x=>x.tile.device.id)}),signal:controller.signal});
 if(!response.ok)throw Error('Could not create collection');
 key=(await response.json()).id;
 while(!controller.signal.aborted&&credentials()){
 const res=await fetch('/api/privacy-batches/'+encodeURIComponent(key),{headers,cache:'no-store',signal:controller.signal});
 if(!res.ok)throw Error('Could not read collection');
 const batch=await res.json();
 summary.textContent='Proxy reports: '+batch.received+'/'+batch.total+' · '+batch.status+' · Run one test locally on each selected companion within five minutes.';
 for(const item of batch.results){const tile=chosen.find(x=>x.tile.device.id===item.device_id)?.tile;if(!tile)continue;tile.healthResult.hidden=false;tile.healthResult.style.whiteSpace='pre-wrap';tile.healthResult.textContent=item.status==='reported'?(item.success?'Passed':'Failed')+' · '+item.protocol+'\n'+item.report:item.status.replaceAll('_',' ');}
 if(batch.status!=='collecting')break;
 await new Promise(resolve=>setTimeout(resolve,2000));
 }
 }catch(e){summary.textContent=controller.signal.aborted?'Collection stopped':'Proxy report collection unavailable';}
 finally{if(key&&controller.signal.aborted&&credentials()){try{await fetch('/api/privacy-batches/'+encodeURIComponent(key)+'/cancel',{method:'POST',headers});}catch(_){summary.textContent='Collection stopped locally; server window expires automatically.';}}if(bulkRun===controller)bulkRun=null;}
 });button('Stop tests',()=>bulkRun?.abort());button('Close',closeBulk);const summary=document.createElement('p');summary.setAttribute('role','status');summary.textContent=entries.length+' visible online devices';bulkPanel.append(summary);}
bulkButton.onclick=()=>{if(bulkPanel.hidden)showBulk();else closeBulk();};
const visible=new Set();let wallKind='phones',wallQuery='';const search=bar.querySelector('#wallSearch');function kindOf(d){const p=String(d.platform||'').toLowerCase();return /android|ios|iphone|ipad/.test(p+' '+String(d.name||'').toLowerCase())?'phones':/windows|linux|mac|darwin|desktop/.test(p)?'computers':typeof deviceKind==='function'?deviceKind(d):'other'}
function credentials(){return typeof password==='string'&&password&&typeof dashboardUnlocked!=='undefined'&&dashboardUnlocked}
function setColumns(){const n=cols.value;grid.style.setProperty('--wall-columns',n==='auto'?'auto-fit':n);grid.style.gridTemplateColumns=n==='auto'?(wallPage?(wallKind==='computers'?'repeat(auto-fill,minmax(min(100%,320px),1fr))':'repeat(auto-fill,minmax(min(100%,230px),1fr))'):'repeat(auto-fit,minmax(min(100%,290px),1fr))'):`repeat(${n},minmax(0,1fr))`;}
function setSize(){grid.dataset.size=size.value;const factor=size.value==='compact'?.32:size.value==='large'?.65:.55,cap=size.value==='compact'?240:size.value==='large'?520:320;for(const tile of tiles.values()){if(!tile.image)continue;const ratio=tile.image.naturalWidth&&tile.image.naturalHeight?tile.image.naturalWidth/tile.image.naturalHeight:9/19;tile.image.style.setProperty('--phone-preview-width',Math.round(Math.max(110,Math.min(cap,wallPage&&size.value==='fit'?(window.innerHeight-250)/2:window.innerHeight*factor))*Math.min(1,ratio))+'px')}}
size.onchange=()=>{setSize();try{localStorage.setItem('zdesk-wall-size',size.value)}catch(_){}};try{const saved=localStorage.getItem('zdesk-wall-size');if(['compact','fit','large'].includes(saved))size.value=saved}catch(_){}setSize();window.addEventListener('resize',setSize);
cols.onchange=()=>{setColumns();try{localStorage.setItem('zdesk-wall-columns',cols.value)}catch(_){}};try{const saved=localStorage.getItem('zdesk-wall-columns');if(['auto','1','2','3','4','5','6'].includes(saved))cols.value=saved}catch(_){}setColumns();
function stop(){if(typeof closeMirrorPicker==='function')closeMirrorPicker();grid.hidden=true;grid.replaceChildren();epoch++;active=false;visible.clear();if(observer){observer.disconnect();observer=null}for(const tile of tiles.values()){tile.image?.removeAttribute('src');tile.request?.abort();if(tile.url)URL.revokeObjectURL(tile.url);tile.url=null;tile.pending=false;tile.pointer=null}tiles.clear();}
function sendCommand(tile,command){if(!credentials()||!tile.device?.online||!tile.device.control)return;if(typeof mirrorCommand==='function')mirrorCommand(command,tile.device.id);tile.queue.push(command);if(tile.queue.length>24)tile.queue=[{type:'release'}];flush(tile);}
async function flush(tile){if(tile.sending||!tile.queue.length)return;tile.sending=true;try{while(tile.queue.length&&active&&credentials()){const batch=tile.queue.splice(0,24);const r=await fetch('/api/devices/'+encodeURIComponent(tile.device.id)+'/commands',{method:'POST',headers:{Authorization:'Bearer '+password,'Content-Type':'application/json'},body:JSON.stringify({commands:batch})});if(!r.ok){tile.queue=[];break}}}catch(_){tile.queue=[]}finally{tile.sending=false}}
function point(img,e){const r=img.getBoundingClientRect(),ratio=Math.min(r.width/(img.naturalWidth||r.width),r.height/(img.naturalHeight||r.height)),w=(img.naturalWidth||r.width)*ratio,h=(img.naturalHeight||r.height)*ratio;return{x:Math.max(0,Math.min(1,(e.clientX-r.left-(r.width-w)/2)/Math.max(w,1))),y:Math.max(0,Math.min(1,(e.clientY-r.top-(r.height-h)/2)/Math.max(h,1)))}}
function bindInput(tile){const img=tile.image;img.addEventListener('pointerdown',e=>{if(!tile.device.control||!tile.device.online||!tile.lastFrame||tile.black||tile.error||Date.now()-tile.lastFrame>10000)return;e.preventDefault();img.setPointerCapture(e.pointerId);img.focus();const p=point(img,e);tile.pointer={id:e.pointerId,start:p,last:p,startX:e.clientX,startY:e.clientY,moved:false,down:e.pointerType==='mouse',button:e.button===2?'right':'left'};if(tile.pointer.down)sendCommand(tile,{type:'pointer_down',...p,button:tile.pointer.button})});
img.addEventListener('pointermove',e=>{const p=tile.pointer;if(!p||p.id!==e.pointerId)return;e.preventDefault();const at=point(img,e);if(!p.down&&Math.hypot(e.clientX-p.startX,e.clientY-p.startY)>8){p.down=true;p.moved=true;sendCommand(tile,{type:'pointer_down',...p.start,button:'left'})}if(p.down){sendCommand(tile,{type:'move',...at});p.last=at}});
function finish(e){const p=tile.pointer;if(!p||p.id!==e.pointerId)return;tile.pointer=null;const at=point(img,e);if(p.down){sendCommand(tile,{type:'move',...at});sendCommand(tile,{type:'pointer_up',...at,button:p.button})}else sendCommand(tile,{type:'click',...at,button:'left'});}
img.addEventListener('pointerup',finish);img.addEventListener('pointercancel',()=>{tile.pointer=null;sendCommand(tile,{type:'release'})});img.addEventListener('lostpointercapture',()=>{if(tile.pointer){tile.pointer=null;sendCommand(tile,{type:'release'})}});
img.addEventListener('contextmenu',e=>e.preventDefault());img.addEventListener('wheel',e=>{if(!tile.device.control)return;e.preventDefault();sendCommand(tile,{type:'scroll',amount:e.deltaY>0?-1:1})},{passive:false});
img.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();img.blur();}else if(e.key==='Escape'){sendCommand(tile,{type:'release'})}});}
async function sync(){if(!active||!credentials()||refreshing)return;refreshing=true;try{const r=await fetch('/api/devices',{headers:{Authorization:'Bearer '+password}});if(!r.ok)return;const allDevices=await r.json();const devices=allDevices.filter(d=>d.online&&(wallKind==='all'||kindOf(d)===wallKind)&&(wallPage||typeof matchesDeviceCategory!=='function'||matchesDeviceCategory(d))&&(!wallQuery||String(d.name).toLowerCase().includes(wallQuery)));const current=new Set(devices.map(d=>d.id));for(const [id,t] of tiles)if(!current.has(id)){if(typeof pickerMaster!=='undefined'&&pickerMaster===id)closeMirrorPicker();t.request?.abort();if(t.url)URL.revokeObjectURL(t.url);t.card?.remove();tiles.delete(id)}
for(const d of devices){let tile=tiles.get(d.id);if(!tile){tile={device:d,url:null,pending:false,sending:false,queue:[],image:null};tiles.set(d.id,tile)}tile.device=d;let card=tile.card;if(!card){card=document.createElement('article');card.className='device';const title=document.createElement('h3');title.textContent=d.name;const head=document.createElement('div');head.className='wall-card-head';const dot=document.createElement('span');dot.className='wall-dot';dot.setAttribute('aria-label','Connected');head.append(dot,title);card.append(head);const health=document.createElement('p');health.className='muted';health.hidden=true;health.setAttribute('role','status');card.append(health);tile.healthResult=health;const open=document.createElement('button');open.className='secondary';open.textContent='⋮';open.title='Open full controls';open.setAttribute('aria-label','Open full controls for '+d.name);open.onclick=()=>selectDevice(tile.device);head.append(open);const master=document.createElement('button');master.type='button';master.className='secondary';master.onclick=()=>{if(typeof chooseWallMaster==='function')chooseWallMaster(tile.device.id,tile.mirrorHost)};const actions=document.createElement('div');actions.className='wall-card-actions';actions.append(master);if(/android/i.test(String(d.platform||'')+' '+d.name)){const test=document.createElement('button');test.type='button';test.className='secondary';test.textContent='Network test';test.onclick=async()=>{const panel=tile.networkHelp;panel.hidden=!panel.hidden;if(panel.hidden)return;panel.textContent='Loading device diagnostic history…';try{const response=await fetch('/api/devices/'+encodeURIComponent(tile.device.id)+'/privacy-results',{headers:{Authorization:'Bearer '+password},cache:'no-store'});if(!response.ok)throw Error('History unavailable');const rows=await response.json();panel.replaceChildren();const instructions=document.createElement('p');instructions.textContent='Run a privacy test locally in the updated Android companion. Credentials stay on the device.';panel.append(instructions);for(const row of rows){const item=document.createElement('pre');item.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px';item.textContent=new Date(row.created*1000).toLocaleString()+' · '+row.protocol+' · '+(row.success?'Passed':'Failed')+'\n'+row.report;panel.append(item);}if(!rows.length)panel.append(document.createTextNode('No reported tests yet.'));}catch(e){panel.textContent='Diagnostic history unavailable. Check deployment and device pairing.';}};actions.append(test);const panel=document.createElement('p');panel.className='muted';panel.hidden=true;panel.textContent='On this phone, open the updated ZDesk companion and choose Network privacy test. Enter proxy credentials locally in the protected dialog. Results appear on the live screen; ordinary traffic and mirroring stay direct.';card.append(panel);tile.networkHelp=panel}tile.actions=actions;tile.master=master;const stopMaster=document.createElement('button');stopMaster.type='button';stopMaster.className='secondary';stopMaster.textContent='Stop mirroring';stopMaster.hidden=true;stopMaster.onclick=()=>stopWallMirroring(tile.device.id);actions.append(stopMaster);tile.stopMaster=stopMaster;const badge=document.createElement('p');badge.className='muted';badge.style.margin='6px 0';badge.hidden=true;card.append(badge);tile.mirrorBadge=badge;const host=document.createElement('div');host.className='wall-picker-host';tile.mirrorHost=host;grid.append(card);tile.card=card}card.querySelector('button').disabled=!d.online;tile.master.hidden=false;tile.master.disabled=!d.online||!d.control;const isMaster=typeof syncMaster!=='undefined'&&syncMaster.value===d.id;tile.master.textContent=isMaster&&typeof syncEnabled!=='undefined'&&syncEnabled.checked?'Master · edit followers':'Make master';tile.master.setAttribute('aria-pressed',String(isMaster&&syncEnabled.checked));updateMirrorTile(tile);if(!tile.image||tile.image.parentElement!==card){const img=document.createElement('img');img.className='wall-preview'+(/android|ios|iphone|ipad/i.test((d.platform||'')+' '+d.name)?' phone-preview':'');img.alt='Live screen of '+d.name;img.tabIndex=0;img.draggable=false;img.hidden=!d.online;const status=document.createElement('div');status.className='wall-status';card.append(img,status,tile.actions,tile.mirrorHost);tile.image=img;tile.status=status;bindInput(tile);observer?.observe(img)}tile.image.hidden=!d.online;if(!tile.lastFrame)tile.status.textContent='Waiting for screen frames…';}
setSize();report();
}catch(_){info.textContent='Unable to refresh device wall'}finally{refreshing=false}}
function updateMirrorTile(tile){const id=tile.device.id,enabled=typeof syncEnabled!=='undefined'&&syncEnabled.checked,master=enabled&&syncMaster.value===id,follower=enabled&&syncSelected.has(id);tile.card.classList.toggle('is-master',master);tile.master.textContent=master?'Master ▾ ('+syncSelected.size+')':'Make Master';tile.master.setAttribute('aria-pressed',String(master));tile.stopMaster.hidden=!master;tile.mirrorBadge.hidden=!master&&!follower;tile.mirrorBadge.textContent=master?'MASTER · '+syncSelected.size+' following':follower?'FOLLOWING · '+(syncDevices.find(d=>d.id===syncMaster.value)?.name||'master'):'';}
function report(){const list=[...tiles.values()],now=Date.now();const live=list.filter(t=>t.lastFrame&&now-t.lastFrame<10000&&!t.black&&!t.error).length;info.textContent=live+' of '+list.length+' connected screens live · '+(list.length-live)+' waiting / unavailable'}
async function poll(){if(!active||!credentials()||document.hidden)return;const generation=epoch,list=[...tiles.values()];if(!list.length)return;let slots=Math.max(0,4-list.filter(t=>t.pending).length),visited=0;
while(slots>0&&visited<list.length){const tile=list[pollCursor++%list.length];visited++;if(!tile.image||tile.pending||!tile.device.online)continue;slots--;tile.pending=true;const controller=new AbortController();tile.request=controller;const timeout=setTimeout(()=>controller.abort(),4500);
(async()=>{try{const r=await fetch('/api/devices/'+encodeURIComponent(tile.device.id)+'/frame?since='+(tile.seq??-1),{headers:{Authorization:'Bearer '+password},cache:'no-store',signal:controller.signal});if(r.status===204){if(tile.lastFrame&&Date.now()-tile.lastFrame>10000){tile.error=true;tile.status.classList.remove('is-live');tile.status.textContent='No fresh frames · check active screen sharing on phone'}return}if(!r.ok)throw Error('Screen unavailable (HTTP '+r.status+')');const blob=await r.blob();if(!blob.size||!blob.type.startsWith('image/'))throw Error('Invalid screen frame');if(generation!==epoch||!tile.image?.isConnected)return;const url=URL.createObjectURL(blob),previous=tile.url;const decoded=new Image();decoded.src=url;try{await decoded.decode()}catch(e){URL.revokeObjectURL(url);throw Error('Screen frame could not be decoded')}if(generation!==epoch||!tile.image?.isConnected){URL.revokeObjectURL(url);return}tile.image.src=url;tile.image.style.aspectRatio=decoded.naturalWidth+' / '+decoded.naturalHeight;setSize();tile.url=url;if(previous)URL.revokeObjectURL(previous);const seq=r.headers.get('X-Frame-Seq');if(seq!==null)tile.seq=Number(seq);tile.lastFrame=Date.now();tile.error=false;const canvas=document.createElement('canvas');canvas.width=16;canvas.height=16;const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(decoded,0,0,16,16);const pixels=ctx.getImageData(0,0,16,16).data;let bright=0;for(let i=0;i<pixels.length;i+=4)if(Math.max(pixels[i],pixels[i+1],pixels[i+2])>18)bright++;tile.black=bright<3;tile.status.classList.toggle('is-live',!tile.black);tile.status.textContent=tile.black?'Black frame from phone · check unlocked screen and approved sharing.':(tile.device.control?'Live · tap or swipe to control':'Live · view only')}catch(e){tile.error=true;tile.status?.classList.remove('is-live');if(tile.status)tile.status.textContent=(e.name==='AbortError'?'Screen request timed out':e.message)+' · retrying'}finally{clearTimeout(timeout);tile.pending=false;tile.request=null;report()}})()}report()}
function start(){stop();grid.hidden=false;active=true;pollCursor=0;sync();}
function applyWallPage(){const next=!!credentials()&&location.hash==='#device-wall';if(next===wallPage)return;wallPage=next;document.body.classList.toggle('wall-page',next);setColumns();setSize();bar.querySelector('#wallPage').textContent=next?'Back to dashboard':'Open device wall';bar.querySelector('#wallLock').hidden=!next;if(next){previousToggle=toggle.checked;toggle.checked=true;if(!active)start();else sync();window.scrollTo(0,0)}else{if(typeof endView==='function'&&selected)endView();toggle.checked=previousToggle;if(!toggle.checked)stop();else sync()}}
bar.querySelector('#wallPage').onclick=()=>{location.hash=wallPage?'dashboard':'device-wall';applyWallPage()};
bar.querySelector('#wallLock').onclick=()=>{document.getElementById('logout').click();applyWallPage()};
window.addEventListener('hashchange',applyWallPage);
window.addEventListener('zdesk-unlock',applyWallPage);
window.addEventListener('zdesk-lock',()=>{applyWallPage();stop()});
toggle.onchange=()=>{if(toggle.checked&&credentials())start();else stop()};
bar.querySelector('#wallRefresh').onclick=()=>{for(const t of tiles.values()){t.seq=-1;t.request?.abort()}sync();poll()};
bar.querySelector('.wall-tabs').addEventListener('click',e=>{const b=e.target.closest('button[data-kind]');if(!b)return;closeBulk();wallKind=b.dataset.kind;for(const x of bar.querySelectorAll('[data-kind]'))x.setAttribute('aria-pressed',String(x===b));setColumns();sync()});search.addEventListener('input',()=>{closeBulk();wallQuery=search.value.trim().toLowerCase();sync()});window.addEventListener('zdesk-category-change',sync);
window.addEventListener('zdesk-master-change',()=>{for(const tile of tiles.values())updateMirrorTile(tile);sync()});
setInterval(()=>{applyWallPage();if(toggle.checked&&credentials()&&!active)start();if((!toggle.checked||!credentials())&&active)stop();if(active)sync()},5000);
setInterval(poll,350);
setInterval(()=>{if(!active)return;for(const tile of tiles.values())if(tile.pointer?.down&&tile.device?.online&&tile.device.control)sendCommand(tile,{type:'hold'})},350);
window.addEventListener('pagehide',stop);
})();
