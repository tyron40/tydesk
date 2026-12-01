/* ZDesk multi-device wall. Each tile has its own stream and input queue. */
(()=>{
'use strict';
const deviceList=document.getElementById('devices'), dashboard=document.getElementById('dashboard');
const grid=document.createElement('div');grid.id='wallDevices';grid.className='grid wall-grid';
if(!grid||!dashboard)return;
const bar=document.createElement('div');
bar.className='row wall-toolbar';
bar.innerHTML='<strong>Remote screen wall</strong><label>Columns <select id="wallCols"><option value="auto">Auto</option><option value="1">1</option><option value="2">2</option><option value="3">3</option><option value="4">4</option><option value="5">5</option><option value="6">6</option></select></label><label>Screen size <select id="wallSize"><option value="compact">Compact</option><option value="fit" selected>Fit</option><option value="large">Large</option></select></label><label><input id="wallLive" type="checkbox"> Live previews</label><button class="secondary" id="wallRefresh" type="button">Refresh</button><button type="button" id="wallPage" class="secondary">Open device wall</button><button type="button" id="wallLock" class="secondary" hidden>Lock</button><span id="wallInfo" class="muted" role="status"></span>';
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
document.head.append(css);
grid.classList.add('wall-grid');
const size=bar.querySelector('#wallSize'),cols=bar.querySelector('#wallCols'),toggle=bar.querySelector('#wallLive'),info=bar.querySelector('#wallInfo');
let tiles=new Map(),epoch=0,active=false,observer=null,refreshing=false,pollCursor=0,wallPage=false,previousToggle=false;
const visible=new Set();
function credentials(){return typeof password==='string'&&password&&typeof dashboardUnlocked!=='undefined'&&dashboardUnlocked}
function setColumns(){const n=cols.value;grid.style.setProperty('--wall-columns',n==='auto'?'auto-fit':n);grid.style.gridTemplateColumns=n==='auto'?(wallPage?'repeat(auto-fit,minmax(min(100%,210px),1fr))':'repeat(auto-fit,minmax(min(100%,290px),1fr))'):`repeat(${n},minmax(0,1fr))`;}
function setSize(){grid.dataset.size=size.value;const factor=size.value==='compact'?.38:size.value==='large'?.72:.55,cap=size.value==='compact'?300:size.value==='large'?650:420;for(const tile of tiles.values()){if(!tile.image)continue;const ratio=tile.image.naturalWidth&&tile.image.naturalHeight?tile.image.naturalWidth/tile.image.naturalHeight:9/19;tile.image.style.setProperty('--phone-preview-width',Math.round(Math.min(cap,window.innerHeight*factor)*Math.min(1,ratio))+'px')}}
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
async function sync(){if(!active||!credentials()||refreshing)return;refreshing=true;try{const r=await fetch('/api/devices',{headers:{Authorization:'Bearer '+password}});if(!r.ok)return;const allDevices=await r.json();const devices=allDevices.filter(d=>d.online&&(wallPage||typeof matchesDeviceCategory!=='function'||matchesDeviceCategory(d)));const current=new Set(devices.map(d=>d.id));for(const [id,t] of tiles)if(!current.has(id)){if(typeof pickerMaster!=='undefined'&&pickerMaster===id)closeMirrorPicker();t.request?.abort();if(t.url)URL.revokeObjectURL(t.url);t.card?.remove();tiles.delete(id)}
for(const d of devices){let tile=tiles.get(d.id);if(!tile){tile={device:d,url:null,pending:false,sending:false,queue:[],image:null};tiles.set(d.id,tile)}tile.device=d;let card=tile.card;if(!card){card=document.createElement('article');card.className='device';const title=document.createElement('h3');title.textContent=d.name;card.append(title);const open=document.createElement('button');open.className='secondary';open.textContent='Open full controls';open.onclick=()=>selectDevice(tile.device);card.append(open);const master=document.createElement('button');master.type='button';master.className='secondary';master.onclick=()=>{if(typeof chooseWallMaster==='function')chooseWallMaster(tile.device.id,tile.mirrorHost)};card.append(master);tile.master=master;const stopMaster=document.createElement('button');stopMaster.type='button';stopMaster.className='secondary';stopMaster.textContent='Stop mirroring';stopMaster.hidden=true;stopMaster.onclick=()=>stopWallMirroring(tile.device.id);card.append(stopMaster);tile.stopMaster=stopMaster;const badge=document.createElement('p');badge.className='muted';badge.style.margin='6px 0';badge.hidden=true;card.append(badge);tile.mirrorBadge=badge;const host=document.createElement('div');card.append(host);tile.mirrorHost=host;grid.append(card);tile.card=card}card.querySelector('button').disabled=!d.online;tile.master.hidden=false;tile.master.disabled=!d.online||!d.control;const isMaster=typeof syncMaster!=='undefined'&&syncMaster.value===d.id;tile.master.textContent=isMaster&&typeof syncEnabled!=='undefined'&&syncEnabled.checked?'Master · edit followers':'Make master';tile.master.setAttribute('aria-pressed',String(isMaster&&syncEnabled.checked));updateMirrorTile(tile);if(!tile.image||tile.image.parentElement!==card){const img=document.createElement('img');img.className='wall-preview'+(/android|ios|iphone|ipad/i.test((d.platform||'')+' '+d.name)?' phone-preview':'');img.alt='Live screen of '+d.name;img.tabIndex=0;img.draggable=false;img.hidden=!d.online;const status=document.createElement('div');status.className='wall-status';card.append(status,img);tile.image=img;tile.status=status;bindInput(tile);observer?.observe(img)}tile.image.hidden=!d.online;if(!tile.lastFrame)tile.status.textContent='Waiting for screen frames…';}
setSize();report();
}catch(_){info.textContent='Unable to refresh device wall'}finally{refreshing=false}}
function updateMirrorTile(tile){const id=tile.device.id,enabled=typeof syncEnabled!=='undefined'&&syncEnabled.checked,master=enabled&&syncMaster.value===id,follower=enabled&&syncSelected.has(id);tile.master.textContent=master?'Edit followers ('+syncSelected.size+')':'Make master';tile.master.setAttribute('aria-pressed',String(master));tile.stopMaster.hidden=!master;tile.mirrorBadge.hidden=!master&&!follower;tile.mirrorBadge.textContent=master?'MASTER · '+syncSelected.size+' following':follower?'FOLLOWING · '+(syncDevices.find(d=>d.id===syncMaster.value)?.name||'master'):'';}
function report(){const list=[...tiles.values()],now=Date.now();const live=list.filter(t=>t.lastFrame&&now-t.lastFrame<10000&&!t.black&&!t.error).length;info.textContent=live+' of '+list.length+' connected screens live · '+(list.length-live)+' waiting / unavailable'}
async function poll(){if(!active||!credentials()||document.hidden)return;const generation=epoch,list=[...tiles.values()];if(!list.length)return;let slots=Math.max(0,4-list.filter(t=>t.pending).length),visited=0;
while(slots>0&&visited<list.length){const tile=list[pollCursor++%list.length];visited++;if(!tile.image||tile.pending||!tile.device.online)continue;slots--;tile.pending=true;const controller=new AbortController();tile.request=controller;const timeout=setTimeout(()=>controller.abort(),4500);
(async()=>{try{const r=await fetch('/api/devices/'+encodeURIComponent(tile.device.id)+'/frame?since='+(tile.seq??-1),{headers:{Authorization:'Bearer '+password},cache:'no-store',signal:controller.signal});if(r.status===204){if(tile.lastFrame&&Date.now()-tile.lastFrame>10000){tile.error=true;tile.status.textContent='No fresh frames · check active screen sharing on phone'}return}if(!r.ok)throw Error('Screen unavailable (HTTP '+r.status+')');const blob=await r.blob();if(!blob.size||!blob.type.startsWith('image/'))throw Error('Invalid screen frame');if(generation!==epoch||!tile.image?.isConnected)return;const url=URL.createObjectURL(blob),previous=tile.url;const decoded=new Image();decoded.src=url;try{await decoded.decode()}catch(e){URL.revokeObjectURL(url);throw Error('Screen frame could not be decoded')}if(generation!==epoch||!tile.image?.isConnected){URL.revokeObjectURL(url);return}tile.image.src=url;tile.image.style.aspectRatio=decoded.naturalWidth+' / '+decoded.naturalHeight;setSize();tile.url=url;if(previous)URL.revokeObjectURL(previous);const seq=r.headers.get('X-Frame-Seq');if(seq!==null)tile.seq=Number(seq);tile.lastFrame=Date.now();tile.error=false;const canvas=document.createElement('canvas');canvas.width=16;canvas.height=16;const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(decoded,0,0,16,16);const pixels=ctx.getImageData(0,0,16,16).data;let bright=0;for(let i=0;i<pixels.length;i+=4)if(Math.max(pixels[i],pixels[i+1],pixels[i+2])>18)bright++;tile.black=bright<3;tile.status.textContent=tile.black?'Black frame from phone · check unlocked screen and approved sharing.':(tile.device.control?'Live · tap or swipe to control':'Live · view only')}catch(e){tile.error=true;if(tile.status)tile.status.textContent=(e.name==='AbortError'?'Screen request timed out':e.message)+' · retrying'}finally{clearTimeout(timeout);tile.pending=false;tile.request=null;report()}})()}report()}
function start(){stop();grid.hidden=false;active=true;pollCursor=0;sync();}
function applyWallPage(){const next=!!credentials()&&location.hash==='#device-wall';if(next===wallPage)return;wallPage=next;document.body.classList.toggle('wall-page',next);setColumns();setSize();bar.querySelector('#wallPage').textContent=next?'Back to dashboard':'Open device wall';bar.querySelector('#wallLock').hidden=!next;if(next){previousToggle=toggle.checked;toggle.checked=true;if(!active)start();else sync();window.scrollTo(0,0)}else{if(typeof endView==='function'&&selected)endView();toggle.checked=previousToggle;if(!toggle.checked)stop();else sync()}}
bar.querySelector('#wallPage').onclick=()=>{location.hash=wallPage?'dashboard':'device-wall';applyWallPage()};
bar.querySelector('#wallLock').onclick=()=>{document.getElementById('logout').click();applyWallPage()};
window.addEventListener('hashchange',applyWallPage);
window.addEventListener('zdesk-unlock',applyWallPage);
window.addEventListener('zdesk-lock',()=>{applyWallPage();stop()});
toggle.onchange=()=>{if(toggle.checked&&credentials())start();else stop()};
bar.querySelector('#wallRefresh').onclick=()=>{for(const t of tiles.values()){t.seq=-1;t.request?.abort()}sync();poll()};
window.addEventListener('zdesk-category-change',sync);
window.addEventListener('zdesk-master-change',()=>{for(const tile of tiles.values())updateMirrorTile(tile);sync()});
setInterval(()=>{applyWallPage();if(toggle.checked&&credentials()&&!active)start();if((!toggle.checked||!credentials())&&active)stop();if(active)sync()},5000);
setInterval(poll,350);
setInterval(()=>{if(!active)return;for(const tile of tiles.values())if(tile.pointer?.down&&tile.device?.online&&tile.device.control)sendCommand(tile,{type:'hold'})},350);
window.addEventListener('pagehide',stop);
})();
