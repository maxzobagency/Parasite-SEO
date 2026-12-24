const $=(q,r=document)=>r.querySelector(q), $$=(q,r=document)=>[...r.querySelectorAll(q)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const href=u=>/^https?:\/\//i.test(u)?esc(u):'#';
const KIND={open:'Publish yourself',likely:'Looks open',submit:'Submit a listing',community:'Community',pitch:'Pitch or pay',unknown:'Not checked',risky:'School or gov site',brand:'Brand site',closed:'No open posting'};
const FREQ={smart:'Smart (decides by itself)','6h':'Every 6 hours',daily:'Daily','3days':'Every 3 days',weekly:'Weekly','2weeks':'Every 2 weeks',monthly:'Monthly',manual:'Only when I scan'};
const CC={us:'United States',gb:'United Kingdom',in:'India',au:'Australia',ca:'Canada',de:'Germany',fr:'France',es:'Spain',br:'Brazil',sg:'Singapore',nz:'New Zealand',ae:'UAE'};
const TABS={sites:'Opportunities',keywords:'Keywords',mine:'My pages',pings:'Pings',settings:'Settings'};
let st={},tab=location.hash.slice(1) in TABS?location.hash.slice(1):'sites',data=[],openRow=null,sel=new Set(),wasRunning=false,limit=100;
let f={view:'todo',kind:'',product:'',q:''},kf={q:'',only:'',product:'',sort:'star'};
const opts=(o,v)=>Object.entries(o).map(([k,l])=>`<option value="${esc(k)}"${k==v?' selected':''}>${esc(l)}</option>`).join('');
async function api(p,body){
  let r;try{r=await fetch('/api/'+p,body?{method:'POST',headers:{'Content-Type':'application/json','X-Scout':'1'},body:JSON.stringify(body)}:{})}catch{throw Error('The tool is not running. Start it again and reload this page.')}
  const d=await r.json().catch(()=>({error:'Something went wrong. Check the black window.'}));if(!r.ok)throw Error(d.error||'Something went wrong');return d}
let poll,tt;function toast(m){const t=$('#toast');t.textContent=m;t.classList.add('on');clearTimeout(tt);tt=setTimeout(()=>t.classList.remove('on'),Math.max(4200,m.length*90))}
const run=fn=>async e=>{try{await fn(e)}catch(x){toast(x.message)}};
const ago=t=>{if(!t)return'never';const m=(Date.now()/1000-t)/60;return m<1?'just now':m<60?Math.floor(m)+' min ago':m<1440?Math.floor(m/60)+' h ago':Math.floor(m/1440)+' d ago'};
const tag=k=>`<span class="tag"><span class="sw k-${k}"></span>${KIND[k]}</span>`;
const legend='<div class="key"><span><i class="sw k-open"></i>You can publish</span><span><i class="sw k-submit"></i>Possible with rules or checking</span><span><i class="sw k-closed"></i>Brand or no open posting</span><span><i class="sw k-risky"></i>School or gov site</span><span><i class="sw k-mine"></i>Your page</span></div>';
const prodOpts=v=>opts({'':'All products',...Object.fromEntries(st.products.map(p=>[p.id,p.name]))},v);

async function status(){
  st=await api('status');$('#demo').hidden=!st.demo;const s=st.scan,on=s?.state==='running';
  $('#nav').innerHTML=Object.entries(TABS).map(([k,l])=>`<button data-tab="${k}"${k===tab?' aria-current="page"':''}>${l}${k==='pings'&&st.unseen?`<b>${st.unseen}</b>`:''}</button>`).join('');
  $('#scan').textContent=on?'Stop scan':'Scan now';$('#scan').disabled=!st.keywords&&!on;
  let t;
  if(on)t=`Scanning ${s.done+s.failed} of ${s.total} keywords${s.done+s.failed>=s.total?'. Checking the new sites':''}`;
  else if(s){t=`Last scan ${ago(s.finished||s.started)}, ${s.done} keywords checked${s.failed?`, <span class="bad">${s.failed} failed</span>`:''}.`;if(s.note)t+=` <span class="${s.state==='failed'?'bad':''}">${esc(s.note)}.</span>`}
  else t='No scan yet.';
  if(st.keywords&&!st.demo)t+=` ${st.auto?`Runs at ${st.scan_time} for the keywords that are due.`:'Automatic checks are off.'} Last 30 days: ${st.used.toLocaleString()} of ${st.cap.toLocaleString()} searches. Credits left: about ${st.pool_left.toLocaleString()}${st.estimate.searches?`, enough for ${Math.floor(st.pool_left/st.estimate.searches*30)} days at this pace`:''}.`;
  if(st.save_error)t+=' <span class="bad">Your last change is not saved to the database yet. Trying again.</span>';
  if(st.db_days!=null&&st.db_days<=10)t+=` <span class="bad">Render's free database expires in ${st.db_days} days. Add SAVE_DB_URL on Render to keep your data (steps in the README).</span>`;
  $('#state').innerHTML=t;
  if(wasRunning&&!on)load();wasRunning=on;clearTimeout(poll);poll=setTimeout(function again(){status().catch(()=>{poll=setTimeout(again,20000)})},on?1500:20000)}
async function load(){
  if(tab==='sites')data=await api('sites');if(tab==='keywords')data=await api('keywords');if(tab==='mine')data=await api('mypages');
  if(tab==='pings'){data=await api('alerts');$('#nav b')?.remove()}if(tab==='settings')data=await api('settings');
  render()}
function render(){({sites:rSites,keywords:rKeys,mine:rMine,pings:rPings,settings:rSet})[tab]()}
function setup(){return `<div class="empty"><h2>Set it up in three steps</h2><ol>
 <li>${st.ready?'SERP API key is saved.':'<button class="link" data-tab="settings">Add a SERP API key</button>. Serper gives 2,500 free searches once, without a card.'}</li>
 <li>${st.keywords?`${st.keywords} keywords are saved.`:'<button class="link" data-add>Add your products and keywords</button>. Paste all 200 at once.'}</li>
 <li>${st.channels?'Pings are set up.':'<button class="link" data-tab="settings">Connect Telegram, Slack, Discord or email</button> so it can ping you.'}</li></ol>
 <p class="mut">Then press Scan now. The first scan saves what ranks today. After that you only hear about what is new.</p></div>`}

/* ---- opportunities */
const isNew=x=>x.flagged&&!x.baseline&&Date.now()/1000-x.flagged<14*86400;const third=x=>!x.own&&x.kind!=='brand';
const VIEWS={todo:['To do',x=>third(x)&&!x.status&&x.n_kw>=st.min_kw],fresh:['New',x=>isNew(x)&&third(x)&&x.status!=='ignored'],shortlist:['Shortlist',x=>x.status==='shortlist'],published:['Published',x=>x.status==='published'],few:['On fewer keywords',x=>third(x)&&!x.status&&x.n_kw<st.min_kw],all:['Every site',()=>true]};
function siteRail(x){const n={};x.pages.forEach(p=>n[p.pos]=(n[p.pos]||0)+1);const max=Math.max(1,...Object.values(n));
  return `<div class="rail" role="img" aria-label="Ranks at positions ${Object.keys(n).join(', ')||'none'}">${Array.from({length:10},(_,i)=>n[i+1]?`<i class="k-${x.own?'mine':x.kind}" style="opacity:${.6+.4*n[i+1]/max}" title="Position ${i+1}: ${n[i+1]} pages">${i+1}</i>`:'<i></i>').join('')}</div>`}
function rSites(){
  if(!data.length){$('#main').innerHTML=setup();return}
  const live=data.filter(x=>x.live),q=f.q.toLowerCase();
  const rows=live.filter(VIEWS[f.view][1]).filter(x=>(!f.kind||x.kind===f.kind)&&(!f.product||x.products.includes(+f.product))&&(!q||(x.site+x.name+x.pages.map(p=>p.keyword).join(' ')).toLowerCase().includes(q)));
  $('#main').innerHTML=`<div class="bar"><div class="seg" role="group" aria-label="View">${Object.entries(VIEWS).map(([k,[l,fn]])=>`<button data-view="${k}" aria-pressed="${k===f.view}">${l} <span class="num">${live.filter(fn).length}</span></button>`).join('')}</div>
   <input type="search" id="q" placeholder="Search site or keyword" aria-label="Search site or keyword" value="${esc(f.q)}"><select id="fk" aria-label="Type">${opts({'':'All types',...KIND},f.kind)}</select><select id="fp" aria-label="Product">${prodOpts(f.product)}</select><a href="/api/export.csv">Export CSV</a></div>${legend}
   ${rows.length?`<table><thead><tr><th title="How widely it ranks, how high, how easy it is to get on, and if it is new">Score</th><th>Site</th><th>How you get in</th><th>Top 10 spots</th><th>Keywords</th><th>Your status</th></tr></thead><tbody>${rows.slice(0,limit).map(siteRow).join('')}</tbody></table>${rows.length>limit?`<p style="margin-top:12px"><button data-more>Show more (${rows.length-limit} left)</button></p>`:''}`:`<div class="empty"><p>${f.view==='fresh'?'No new sites in the last 14 days. The tool pings you when one ranks for ${st.min_kw} or more keywords.':'Nothing here with these filters.'}</p></div>`}`}
function siteRow(x){const o=openRow===x.site;
  return `<tr><td class="score num">${x.score||'<span class="mut sm">n/a</span>'}</td><td><button class="link name" data-open="${esc(x.site)}" aria-expanded="${o}">${esc(x.name)}</button>${isNew(x)?'<span class="new">New</span>':''}${x.name!==x.site?`<div class="mut sm">${esc(x.site)}</div>`:''}</td>
  <td>${x.own?'<span class="tag"><span class="sw k-mine"></span>Your page</span>':tag(x.kind)}<div class="mut sm">${esc(x.how)}</div>${x.rule.includes('removed')?`<div class="mut sm">Note: ${esc(x.rule)}</div>`:''}</td><td>${siteRail(x)}</td><td data-l="Keywords" class="num">${x.n_kw}</td>
  <td><select data-status="${esc(x.site)}" aria-label="Status of ${esc(x.site)}">${opts({'':'To do',shortlist:'Shortlist',published:'Published',ignored:'Ignore'},x.status)}</select></td></tr>
  ${o?`<tr class="more"><td colspan="6"><h3>Pages ranking right now</h3><ul class="pages">${[...x.pages].sort((a,b)=>b.star-a.star||a.pos-b.pos).slice(0,40).map(p=>`<li><b class="num">#${p.pos}</b><span>${esc(p.keyword)}${p.star?' <b>Priority</b>':''} <span class="mut">${p.gl.toUpperCase()}</span></span><a href="${href(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.url.replace(/^https?:\/\/(www\.)?/,''))}</a></li>`).join('')}</ul>
   <p class="sm" style="margin-bottom:12px"><b>Affiliate links:</b> ${esc(x.rule)||'Not checked by this tool. Read the site\'s terms before you post.'}</p>
   <div class="row"><a href="${x.link?href(x.link):'https://'+esc(x.site)}" target="_blank" rel="noopener noreferrer">${x.link?'Open their submit page':'Open the site'}</a><span class="mut sm">First seen ${ago(x.first_seen)}</span><span class="sm">Wrong type? <select data-kind="${esc(x.site)}" aria-label="Type of ${esc(x.site)}">${opts(KIND,x.kind)}</select></span></div></td></tr>`:''}`}

/* ---- keywords */
function rKeys(){
  if(!data.length){$('#main').innerHTML=setup();return}
  const q=kf.q.toLowerCase(),rows=data.filter(k=>(!q||(k.keyword+(k.product||'')).toLowerCase().includes(q))&&(!kf.product||k.product_id==kf.product)&&(!kf.only||(kf.only==='gap'?k.openings&&!k.mine:kf.only==='mine'?k.mine:kf.only==='star'?k.star:k.last_error)));
  if(kf.sort==='chance')rows.sort((a,b)=>(b.chance??-1)-(a.chance??-1)||b.star-a.star);if(kf.sort==='star')rows.sort((a,b)=>b.star-a.star||(b.chance??-1)-(a.chance??-1));
  const ids=new Set(data.map(k=>k.id));sel=new Set([...sel].filter(i=>ids.has(i)));
  $('#main').innerHTML=`<div class="bar"><input type="search" id="kq" placeholder="Search keyword" aria-label="Search keyword" value="${esc(kf.q)}"><select id="ko" style="max-width:none" aria-label="Show">${opts({'':'All keywords',gap:'Open spots, no page of mine',mine:'I am ranking',star:'Priority',err:'Failed last time'},kf.only)}</select><select id="kp" aria-label="Product">${prodOpts(kf.product)}</select><select id="ks" aria-label="Sort">${opts({'':'Sort A to Z',chance:'Best chance first',star:'Priority first'},kf.sort)}</select><span class="sp"></span>
   ${sel.size?`<b class="sm">${sel.size} selected</b><button data-bulk="star">Make priority</button><button data-bulk="unstar">Not priority</button><button data-bulk="scan">Scan these</button><select id="bf" aria-label="Change frequency">${opts({'':'Change frequency',...FREQ},'')}</select><button data-bulk="delete">Delete</button>`:`<span class="mut sm">${rows.length} keywords</span>`}</div>${legend}
   <table><thead><tr><th><input type="checkbox" id="all" aria-label="Select all shown"></th><th>Keyword</th><th>Google top 10</th><th title="How many sites you can post on already rank, and how high">Your chance</th><th>You</th><th>Checked</th></tr></thead><tbody>${rows.slice(0,limit).map(k=>`<tr><td><input type="checkbox" data-sel="${k.id}"${sel.has(k.id)?' checked':''} aria-label="Select ${esc(k.keyword)}"></td>
   <td><button class="link name" data-kw="${k.id}">${esc(k.keyword)}</button>${k.star?'<span class="new">Priority</span>':''}<div class="mut sm">${esc(k.product||'No product')}, ${CC[k.gl]||k.gl}</div></td>
   <td>${k.rail.length?`<div class="rail">${Array.from({length:10},(_,i)=>{const r=k.rail.find(r=>r.pos===i+1);return r?`<i class="k-${r.kind}" title="#${r.pos} ${esc(r.name)}">${r.pos}</i>`:'<i></i>'}).join('')}</div>`:'<span class="mut sm">Not scanned yet</span>'}</td>
   <td data-l="Your chance">${k.chance==null?'<span class="mut">Not known</span>':`<b>${k.chance>=65?'High':k.chance>=35?'Medium':'Low'}</b><div class="mut sm">${k.openings} open ${k.openings===1?'spot':'spots'}</div>`}</td><td data-l="You" class="num">${k.mine?'#'+k.mine:'<span class="mut">None</span>'}</td><td data-l="Checked" class="sm">${ago(k.last_scan)}<div class="mut">${k.freq==='smart'?(k.star?'Priority, every 3 days':k.checks>1?({3:'Changes often',7:'Changes sometimes',14:'Stable',30:'Stable, no open sites'}[k.gap]+`, every ${k.every} days`):'Smart, still learning'):FREQ[k.freq]}</div>${k.last_error?`<div class="bad">${esc(k.last_error)}</div>`:''}</td></tr>`).join('')}</tbody></table>${rows.length>limit?`<p style="margin-top:12px"><button data-more>Show more (${rows.length-limit} left)</button></p>`:''}`;
  $('#main').dataset.ids=JSON.stringify(rows.map(k=>k.id))}
async function kwDialog(id){const d=await api('keywords/'+id);
  const mv=r=>r.was==null?(d.prev_ts?'<span class="new" style="margin:0">New</span>':''):r.was===r.pos?'<span class="mut">same</span>':`<span class="mut">was #${r.was}</span>`;
  show(`<h2 id="dlg-t">${esc(d.keyword)}</h2><p class="mut sm">${CC[d.gl]||d.gl}. Checked ${ago(d.ts)}${d.prev_ts?`, compared with ${ago(d.prev_ts)}`:''}.</p>
  <ul class="pages" style="margin-top:14px">${d.results.map(r=>`<li style="grid-template-columns:36px 1fr 70px"><b class="num">#${r.pos}</b><span><a href="${href(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a><br><span class="tag mut"><span class="sw k-${r.kind}"></span>${esc(r.name)}, ${r.kind==='mine'?'Your page':KIND[r.kind]}</span></span><span class="sm">${mv(r)}</span></li>`).join('')||'<li>Not scanned yet</li>'}</ul>
  ${d.gone.length?`<h3>Dropped out since last check</h3><ul class="pages">${d.gone.map(g=>`<li style="grid-template-columns:36px 1fr"><b class="num">#${g.pos}</b><a href="${href(g.url)}" target="_blank" rel="noopener noreferrer">${esc(g.url)}</a></li>`).join('')}</ul>`:''}<div class="foot"><button data-close>Close</button></div>`)}

/* ---- my pages, pings */
function rMine(){$('#main').innerHTML=`<h2>My pages</h2><p class="mut" style="max-width:68ch">Paste the links of articles you published anywhere, or your own domain. The tool marks them in blue and pings you when one enters or leaves the top 10.</p>
  <form id="mf" style="margin:0 0 20px;max-width:680px"><label for="mu">Links or domains <small>one per line</small></label><textarea id="mu" rows="3" placeholder="medium.com/@you/acme-coupon-code&#10;yourdomain.com"></textarea><div style="margin-top:8px"><button class="pri">Save pages</button></div></form>
  ${data.length?`<table><thead><tr><th>Page or domain</th><th>In the top 10 for</th><th></th></tr></thead><tbody>${data.map(m=>`<tr><td style="overflow-wrap:anywhere">${esc(m.pattern)}</td><td>${m.ranks.length?m.ranks.slice(0,12).map(r=>`<div class="sm"><b class="num">#${r.pos}</b> ${esc(r.keyword)}</div>`).join(''):'<span class="mut sm">Nothing yet</span>'}</td><td><button data-delmine="${m.id}">Remove</button></td></tr>`).join('')}</tbody></table>`:''}`}
function rPings(){$('#main').innerHTML=`<h2>Pings</h2><p class="mut" style="margin-bottom:16px">Everything the tool told you, newest first.${st.channels?'':' No channel is connected, so these stay here. <button class="link" data-tab="settings">Connect one</button>.'}</p>${data.length?data.map(a=>{const d=JSON.parse(a.delivery||'{}');return `<article class="ping"><div class="row"><h3 style="margin:0">${esc(a.title)}</h3><span class="mut sm">${ago(a.ts)}</span>${Object.entries(d).map(([k,v])=>`<span class="sm ${v==='ok'?'mut':'bad'}">${esc(k)}: ${v==='ok'?'sent':esc(v)}</span>`).join('')}</div><pre>${esc(a.body)}</pre></article>`}).join(''):'<div class="empty"><p>No pings yet. The first one comes after your first scan.</p></div>'}`}

/* ---- settings */
function rSet(){const s=data,sec=(k,l,h='')=>`<label for="s-${k}">${l} <small>${s[k]?`saved${k==='serper_key'?', ends in '+esc(s.serper_tail):''}. Leave blank to keep it, type - to remove it`:h}</small></label><input id="s-${k}" name="${k}" type="text" class="hide" autocomplete="off" autocapitalize="off" spellcheck="false" data-lpignore="true" data-1p-ignore data-bwignore>`,inp=(k,l,h='',t='text')=>`<label for="s-${k}">${l} <small>${h}</small></label><input id="s-${k}" name="${k}" type="${t}" value="${esc(s[k])}">`,sl=(k,l,o)=>`<label for="s-${k}">${l}</label><select id="s-${k}" name="${k}" style="width:100%">${opts(o,s[k])}</select>`;
  $('#main').innerHTML=`<form id="sf"><div class="set">
  <section><h2>Google data</h2>${sl('provider','SERP API',{serper:'Serper, about $1 per 1,000 (2,500 free)',dfs_queue:'DataForSEO queue, about $0.60 per 1,000 (slower)',dfs_live:'DataForSEO live, about $2 per 1,000',serpapi:'SerpApi, about $25 per 1,000 (250 free a month)'})}
   <div data-for="serper">${sec('serper_key','Serper API key','from serper.dev')}</div><div data-for="dfs_queue dfs_live">${sec('dfs_login','DataForSEO login')}${sec('dfs_password','DataForSEO API password')}</div><div data-for="serpapi">${sec('serpapi_key','SerpApi key','from serpapi.com')}</div></section>
  <section><h2>Automatic checks</h2>${sl('auto','Check keywords when they are due',{1:'Yes',0:'No, only when I press Scan now'})}<div class="f"><div>${inp('scan_time','Time','24-hour, like 08:10')}</div><div>${inp('timezone','Timezone')}</div></div><div class="f"><div>${inp('month_cap','Monthly search limit','it never goes over this','number')}</div><div>${inp('pool','Credits you have','edit after a top-up','number')}</div></div>${sl('probe','Open the homepage of unknown sites to look for submit pages',{1:'Yes',0:'No'})}</section>
  <section><h2>What to ping</h2>${inp('min_kw','Flag a site when it ranks for this many keywords','','number')}${sl('ping_sites','Which sites',{all:'Every new site, I will decide',can_post:'Only sites where anyone can post'})}${sl('ping_moves','New rankings on platforms already found',{1:'Yes',0:'No'})}<p class="mut sm" style="margin-top:12px">You always get a ping when your own page enters or leaves the top 10, or when a scan fails.</p></section>
  <section><h2>Telegram</h2><p class="mut sm">Message @BotFather, send /newbot, and paste the token here. Save. Then send your bot any message and press Find my chat.</p>${sec('tg_token','Bot token')}${inp('tg_chat','Chat ID')}<div style="margin-top:10px"><button type="button" id="tgf">Find my chat</button></div></section>
  <section><h2>Slack or Discord</h2>${sec('webhook','Webhook link','incoming webhook of your channel')}</section>
  <section><h2>Email</h2><p class="mut sm">${st.hosted?'Email does not work on Render\'s free plan, because Render blocks it. Use Telegram, Slack or Discord.':'For Gmail, use an app password, not your normal password.'}</p><div class="f"><div>${inp('smtp_host','SMTP server')}</div><div>${inp('smtp_port','Port','','number')}</div></div>${inp('smtp_user','Send from','','email')}${sec('smtp_password','App password')}${inp('email_to','Send to','','email')}</section></div>
  <div class="foot" style="justify-content:flex-start"><button class="pri">Save settings</button><button type="button" id="tp">Send a test ping</button></div></form>`;prov()}
const prov=()=>$$('[data-for]').forEach(d=>d.hidden=!d.dataset.for.split(' ').includes($('#s-provider').value));

/* ---- dialogs */
function show(h){$('#dlg').innerHTML=h;if(!$('#dlg').open)$('#dlg').showModal();$('#dlg').scrollTop=0}
function confirmBox(title,text,btn,fn,btn2,fn2){show(`<h2 id="dlg-t">${esc(title)}</h2><p>${esc(text)}</p><div class="foot"><button data-close>Cancel</button>${btn2?`<button id="alt">${esc(btn2)}</button>`:''}<button class="pri" id="yes">${esc(btn)}</button></div>`);if(btn2)$('#alt').onclick=run(async()=>{$('#dlg').close();await fn2()});$('#yes').onclick=run(async()=>{$('#dlg').close();await fn()})}
const PAT=['{product} coupon code','{product} discount code','{product} promo code','{product} review','{product} pricing','{product} alternatives'];
function addDialog(){show(`<form id="af"><h2 id="dlg-t">Add keywords</h2><p class="mut">Paste your products and tick the patterns. Or paste ready keywords. Or both.</p>
  <label for="a-p">Products <small>one per line. Add your link after a | if you want: Acme | https://...</small></label><textarea id="a-p" rows="6"></textarea>
  <label>Keyword patterns</label><div>${PAT.map((p,i)=>`<label class="ck"><input type="checkbox" name="t" value="${p}"${i<2?' checked':''}>${p}</label>`).join('')}</div><input id="a-c" aria-label="Your own pattern" placeholder="Your own pattern, like {product} black friday deal">
  <label for="a-k">Ready keywords <small>one per line</small></label><textarea id="a-k" rows="4"></textarea>
  <div class="f"><div><label for="a-g">Country</label><select id="a-g">${opts(CC,'us')}</select></div><div><label for="a-h">Language <small>2 letters</small></label><input id="a-h" value="en" maxlength="2"></div><div><label for="a-f">Check</label><select id="a-f">${opts(FREQ,'smart')}</select></div></div>
  <div class="foot"><p class="sm mut" id="a-e"></p><button type="button" data-close>Cancel</button><button class="pri">Save keywords</button></div></form>`);$('#a-p').focus()}
const addBody=()=>({products:$('#a-p').value,keywords:$('#a-k').value,templates:[...$$('[name=t]:checked').map(x=>x.value),$('#a-c').value],gl:$('#a-g').value,hl:$('#a-h').value.toLowerCase(),freq:$('#a-f').value});
let et;function est(){clearTimeout(et);et=setTimeout(async()=>{try{const d=await api('keywords',{...addBody(),preview:1});if($('#a-e'))$('#a-e').textContent=d.count?`${d.count} keywords, about ${d.searches.toLocaleString()} searches a month${d.usd?` ($${d.usd})`:''}`:''}catch(x){if($('#a-e'))$('#a-e').textContent=x.message}},300)}
function go(t){tab=t;openRow=null;limit=100;location.hash=t;$$('#nav button').forEach(b=>b.dataset.tab===t?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current'));return load()}
async function scan(ids,due){const d=await api('scan',ids?{ids}:due?{due:1}:{});toast(d.note||'Scan started');wasRunning=true;await status()}
async function refresh(){const s=await api('status');st=s;$('#scan').textContent=s.scan?.state==='running'?'Stop scan':'Scan now';$('#scan').disabled=!s.keywords}

document.addEventListener('click',run(async e=>{const t=e.target.closest('button,a');if(!t)return;const d=t.dataset;
  if(d.tab)return go(d.tab);if('close'in d)return $('#dlg').close();if('add'in d||t.id==='add')return addDialog();
  if(t.id==='scan'){if(st.scan?.state==='running'){await api('scan',{stop:1});return toast('Stopping')}
    if(!st.ready){await go('settings');return toast('Add your SERP API key first')}
    const n=Math.min(st.due,st.left);if(n&&st.due<st.keywords)return confirmBox('What should I check?',`${st.due} keywords are due. The rest were checked recently and do not need it yet. You have ${st.left.toLocaleString()} searches left this month.`,`Check ${n} due`,()=>scan(null,1),`Check all ${Math.min(st.keywords,st.left)}`,()=>scan());
    return confirmBox(st.due?'Scan all keywords now?':'Nothing is due yet. Scan all anyway?',`This uses ${Math.min(st.keywords,st.left)} searches. You have used ${st.used.toLocaleString()} of ${st.cap.toLocaleString()} in the last 30 days.`,'Scan now',()=>scan())}
  if(d.view){f.view=d.view;limit=100;return render()}if('more'in d){limit+=100;return render()}
  if(d.open){openRow=openRow===d.open?null:d.open;render();return $(`[data-open="${CSS.escape(d.open)}"]`)?.focus()}
  if(d.kw)return kwDialog(d.kw);
  if(d.bulk==='scan'){const ids=[...sel];return confirmBox('Scan selected keywords?',`This uses ${ids.length} searches.`,'Scan now',()=>scan(ids))}
  if(d.bulk==='star'||d.bulk==='unstar'){await api('keywords/bulk',{action:'star',on:d.bulk==='star',ids:[...sel]});sel.clear();toast('Saved');return load()}
  if(d.bulk==='delete'){const ids=[...sel];return confirmBox(`Delete ${ids.length} keywords?`,'Their saved rankings are deleted too. You cannot undo this.','Delete',async()=>{await api('keywords/bulk',{action:'delete',ids});sel.clear();await refresh();await load()})}
  if(d.delmine){await api('mypages',{delete:d.delmine});return load()}
  if(t.id==='tgf'){await saveSet();const r=await api('telegram-chat',{});toast('Chat found: '+r.chat);return load()}
  if(t.id==='tp'){await saveSet();const r=await api('test-ping',{});toast(Object.entries(r).map(([k,v])=>`${k}: ${v==='ok'?'sent':v}`).join(', '));return load()}}));
document.addEventListener('change',run(async e=>{const t=e.target,d=t.dataset;
  if(t.id==='fk'){f.kind=t.value;return render()}if(t.id==='fp'){f.product=t.value;return render()}if(t.id==='ko'){kf.only=t.value;return render()}if(t.id==='kp'){kf.product=t.value;return render()}if(t.id==='ks'){kf.sort=t.value;return render()}
  if(d.status!=null){await api('sites/update',{site:d.status,status:t.value});toast('Saved');return load()}
  if(d.kind){await api('sites/update',{site:d.kind,kind:t.value});toast('Saved');return load()}
  if(d.sel){t.checked?sel.add(+d.sel):sel.delete(+d.sel);return render()}
  if(t.id==='all'){const ids=JSON.parse($('#main').dataset.ids);t.checked?ids.forEach(i=>sel.add(i)):sel.clear();render();$('#all').checked=sel.size>0;return}
  if(t.id==='bf'&&t.value){await api('keywords/bulk',{action:'freq',freq:t.value,ids:[...sel]});sel.clear();toast('Saved');await refresh();return load()}
  if(t.id==='s-provider')prov();if(t.closest('#af'))est()}));
document.addEventListener('input',e=>{const t=e.target;if(t.id==='q'||t.id==='kq'){t.id==='q'?f.q=t.value:kf.q=t.value;const p=t.selectionStart;render();const n=$('#'+t.id);n?.focus();n?.setSelectionRange(p,p)}else if(t.closest('#af'))est()});
const saveSet=()=>api('settings',Object.fromEntries(new FormData($('#sf'))));
document.addEventListener('submit',run(async e=>{e.preventDefault();
  if(e.target.id==='af'){const r=await api('keywords',addBody());$('#dlg').close();toast(`${r.added} keywords added${r.skipped?`, ${r.skipped} were already there`:''}`);await refresh();return go('keywords')}
  if(e.target.id==='mf'){await api('mypages',{urls:$('#mu').value});toast('Saved');return load()}
  if(e.target.id==='sf'){toast('Saving');const nk=$('#s-serper_key').value.trim();await saveSet();toast(nk&&nk!=='-'?'Saved. Serper accepted your key':'Settings saved');await refresh();return load()}}));
status().then(load).catch(x=>{$('#state').textContent=x.message});
