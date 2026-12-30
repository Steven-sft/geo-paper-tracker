(() => {
'use strict'
const $ = selector => document.querySelector(selector)
const feed = window.GEO_FEED
const esc = s => String(s ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const paths = {
 news:'M4 4h16v16H4z M8 8h3v4H8z M15 8h1m-1 4h1M8 16h8',
 db:'M4 5a8 3 0 1 0 16 0a8 3 0 1 0 -16 0v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0',
 save:'M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1z',
 history:'M3.5 11a8.6 8.6 0 1 1 2 7 M3.5 4v7h6 M12 7v5l3 2',
 search:'M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15l6 6',
 clock:'M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0 M12 7v5l3 2',
 book:'M3 4q5-1 9 2q4-3 9-2v15q-5-1-9 2q-4-3-9-2zM12 6v15',
 layers:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
 sort:'M3 5h12M3 11h8M3 17h5M17 10v11l-4-4m4 4 4-4',
 down:'m6 9 6 6 6-6',
 list:'M8 5h13M8 12h13M8 19h13 M3 5h.5M3 12h.5M3 19h.5',
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 sliders:'M3 7h6m4 0h8M3 17h10m4 0h4M13 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 close:'M6 6l12 12M6 18 18 6',
 refresh:'M4 11a8 8 0 1 1 2 7 M4 5v6h6',
 calendar:'M4 5h16v16H4z M4 10h16 M8 3v4m8-4v4',
 code:'m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
 arrow:'M4 12h16m-6-6 6 6-6 6',
 external:'M13 4h7v7M20 4 10 14M9 5H4v15h15v-5',
 bulb:'M9 17c0-4-4-4-4-9a7 7 0 1 1 14 0c0 5-4 5-4 9zM10 21h4',
 compass:'M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0M16 8l-2.5 5.5L8 16l2.5-5.5z',
 check:'M4 12l5 5 11-11',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
 pen:'M3 21l5-1L21 7l-4-4L4 16z M14 6l4 4',
}
const icon = key=>`<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`
document.querySelectorAll('[data-icon]').forEach(el=>el.outerHTML=icon(el.dataset.icon))
if(!feed){$('#papers').textContent='没有找到索引。请先运行 python -m tracker。';return}
const {papers,journals}=feed
const tags=['GIS','地球科学','测绘遥感','空间分析','城市与人地']
const categories={cities:'#9864ab',geo:'#108574',human:'#cf733c',comm:'#447abc',elsevier:'#bb652c',arxiv:'#a53641',ieee:'#236c95',taylor:'#7355a0',wiley:'#147876',copernicus:'#537444'}
const core=['cities','geo','human','comm']
const isCore=p=>core.includes(p.journal)
const isPre=p=>p.kind==='preprint'
const venue=p=>p.venue||journals[p.journal]
const journalCount=new Set(papers.map(p=>p.journal)).size
const primary=p=>p.arxivId?'https://arxiv.org/abs/'+p.arxivId:'https://doi.org/'+p.doi
const relevant = p=>p.tags.length>0
const hasData=p=>p.links?.length>0
const fieldPapers=papers.filter(relevant)
const date=feed.updated.slice(0,10), now=new Date(date+'T12:00:00Z')
const today = new Date(Date.now()+8*3600000).toISOString().slice(0,10)
const wk='日一二三四五六'[now.getUTCDay()]
const latest=papers[0].date
const checked=feed.updated.slice(11,16)
const dayLabel=d=>d.replace(/-(\d+)-(\d+)/,(_,m,n)=>' 年 '+Number(m)+' 月 '+Number(n)+' 日')
function getStore(k,def){try{return JSON.parse(localStorage.getItem('scope:'+k))??def}catch{return def}}
function put(k,val){try{localStorage.setItem('scope:'+k,JSON.stringify(val))}catch{notify('浏览器无法保存，当前修改仅本次有效')}}
const saved=new Set(getStore('saved',[]))
const notes=getStore('notes',{})
const stages=getStore('steps',{})
let area='news', scope='relevant', view=getStore('view','list'), page=1, result=[]
const init=()=>({kind:'',venue:'',journals:new Set(),tags:new Set(),days:0,guided:false,pending:false,figures:false,appendix:false,outline:false,data:false,reading:false,from:'',until:''})
let filter=init()
const modal=$('#modal')
const pageSize=12
let timer
function notify(msg){
  $('#toast').textContent=msg
  $('#toast').classList.add('show')
  clearTimeout(timer)
  timer=setTimeout(()=>$('#toast').classList.remove('show'),2400)
}
const navs={news:'论文速递',db:'数据与代码',save:'我的收藏'}
const subtitle={news:'地学论文速递',db:'数据与代码',save:'我的收藏'}
const stats=[['book','出版来源',journalCount,'组'],['layers','相关论文',fieldPapers.length,'篇'],['db','含资源链接',fieldPapers.filter(hasData).length,'篇']]
const completed=p=>!!(p.analysis&&p.outline?.claims?.length)
const guided=p=>p.material?.figures.filter(f=>f.guide).length||0
const shortTime=t=>t?.slice(5,16).replace('T',' ')||''
function pendingText(p,job='paper'){
 const retry=p.queue?.[job]
 const reasons={model:'生成结果需重新核对',network:'服务暂不可用',source:'待补公开摘要或正文',caption:'待补完整图注',document:'暂未取得公开材料'}
 if(retry)return (reasons[retry.reason]||'等待重试')+' · '+shortTime(retry.nextAt)+' 后重试'
 if(job==='figure')return '图解待生成，已加入逐图队列'
 return p.basis?'已排入精读队列 · 按发表日期优先处理':'待补公开摘要或正文 · 将自动回查'
}
function coverage(){
 const g=feed.progress, box=$('#coverage')
 box.hidden=area!=='news'||!g
 if(box.hidden)return
 const metric=(key,title,n,total,hint)=>'<button data-coverage="'+key+'"><span>'+esc(title)+'</span><b>'+n+' <small>/ '+total+'</small></b><progress aria-label="'+esc(title)+'" max="'+Math.max(total,1)+'" value="'+n+'"></progress><small>'+esc(hint)+'</small></button>'
 box.innerHTML=metric('latest',g.latest.slice(5)+' 发表',g.latestComplete,g.latestTotal,'优先精读')+
 metric('all','全库精读',g.complete,g.total,'不含更正等通知')+
 metric('guided','逐图解读',g.explained,g.figures,'已提取图号')+
 '<button data-coverage="pending"><span>待精读</span><b>'+g.remaining+' <small>篇</small></b><small>查看队列 →</small><small>'+esc(shortTime(g.refreshed))+' 更新</small></button>'
}
function header(){
  coverage()
  $('#nav').innerHTML=Object.keys(navs).map(a=>`<button data-area="${a}" class="${a===area?'active':''}">${icon(a)}${navs[a]}${a==='save'&&saved.size?`<small>${saved.size}</small>`:''}</button>`).join('')
  $('#today').innerHTML=`<span class="day">最近检查　${dayLabel(date)}</span><button data-action="info" title="北京时间 · 星期${wk}"><i class="live"></i>${checked} 北京时间</button>`
  $('h1').textContent=subtitle[area]
  $('#stats').innerHTML=area==='save' ? `已收藏 ${saved.size} 篇论文，笔记与进度保存在当前浏览器。` : stats.map(([ic,label,n,unit])=>`<span>${icon(ic)}${label} <b>${n}</b> ${unit}</span>`).join('')
}
const inArea=p=>area==='save'?saved.has(p.doi):area==='db'?hasData(p):true
const rowsForScope=p=>inArea(p)&&(area==='save'||scope==='all'||relevant(p))
const sourcesOrder=['elsevier','arxiv','comm','geo','cities','human','ieee','taylor','wiley','nature','copernicus','mdpi','springer','earth','ess','egu','china']
const byGroup=Object.entries(journals).sort(([a],[b])=>(sourcesOrder.includes(a)?sourcesOrder.indexOf(a):99)-(sourcesOrder.includes(b)?sourcesOrder.indexOf(b):99))
function shortcuts(){
 const choices=[['','所有来源'],['elsevier','Elsevier'],['arxiv','arXiv'],['core','原四刊'],['preprint','预印本'],['journal','期刊论文']]
 const solo=filter.journals.size===1?[...filter.journals][0]:null
 $('#quick').innerHTML=choices.map(([id,name])=>{
   const active=solo?solo===id:!filter.journals.size&&filter.kind===id
   return '<button data-quick="'+id+'" aria-pressed="'+active+'">'+name+'</button>'
 }).join('')+'<button data-quick="reading" aria-pressed="'+filter.reading+'">中文导读</button>'+[['pending','待精读'],['outline','逐条论点'],['guided','有图解'],['figures','有原图'],['appendix','附录已读']].map(([id,label])=>'<button data-quick="'+id+'" aria-pressed="'+filter[id]+'">'+label+'</button>').join('')
}
function sidebar(){
 const rows=papers.filter(rowsForScope)
 const options=(key,opts)=>opts.map(([id,text])=>{
   const n=rows.filter(p=>key==='journals'?p.journal===id:p.tags.includes(id)).length
   return '<label class="choice"><input type="checkbox" data-filter="'+key+'" value="'+esc(id)+'" '+(filter[key].has(id)?'checked':'')+'>'+(key==='journals'?'<i class="dot" style="background:'+(categories[id]||'#537780')+'"></i>':'')+'<span>'+esc(text)+'</span><small>'+n+'</small></label>'
 }).join('')
 const extra=byGroup.slice(6)
 const names=[...new Set(rows.filter(p=>!filter.journals.size||filter.journals.has(p.journal)).map(venue))].sort((a,b)=>a.localeCompare(b))
 const moreOpen=$('#moreSources')?.open||extra.some(([id])=>filter.journals.has(id))
 $('#filters').innerHTML=`<div class="filterTitle">${icon('sliders')}筛选条件<button data-action="reset">重置</button><button class="mobile" data-action="done" aria-label="关闭筛选">${icon('close')}</button></div>
 <section><h3>出版来源与平台</h3>
 ${options('journals',byGroup.slice(0,6))}
 <details id="moreSources" ${moreOpen?'open':''}><summary>更多来源 · ${extra.length}</summary>${options('journals',extra)}</details>
 <select id="venue" aria-label="指定期刊或平台"><option value="">指定期刊或平台</option>${names.map(n=>'<option value="'+esc(n)+'" '+(filter.venue===n?'selected':'')+'>'+esc(n)+'</option>').join('')}</select>
 </section>
 <section><h3>研究方向</h3>${options('tags',tags.map(t=>[t,t]))}</section>
 <section><h3>发表或首次发布</h3>
 <label class="date">${icon('calendar')}<select aria-label="发表时间" id="days">${[[0,'全部时间'],[1,'今天'],[7,'近 7 天'],[31,'近 31 天'],[-1,'自定义日期']].map(([v,t])=>`<option value="${v}" ${filter.days===v?'selected':''}>${t}</option>`).join('')}</select>${icon('down')}</label>
 <div class="range" ${filter.days===-1?'':'hidden'}><input type="date" aria-label="起始日期" value="${filter.from}" id="from">至<input type="date" aria-label="结束日期" value="${filter.until}" id="until"></div>
 </section><section>
 <label class="switch">仅看含中文解读<input type="checkbox" data-filter="reading" ${filter.reading?'checked':''}></label>
 ${area==='db'?'':`<label class="switch">仅看含资源链接<input type="checkbox" data-filter="data" ${filter.data?'checked':''}></label>`}
 </section>
 <button class="mobile solid" data-action="done">查看结果</button>`
}
const gallery=[
 [/marine net|marine n2|nitrogen fixation/,'bloom'],[/phytoplankton|fixation|oceanic nitrogen/,'sea'],[/coral|reef|coastal/,'coast'],[/ocean|sea\s|marine|sea-level|fisher/,'bloom'],
 [/amazon/,'amazon'],[/tree |forest|vegetation/,'trees'],[/peatland/,'forest'],[/temperature|pollution|aerosol|heatwave|nitrogen dioxide/,'night'],[/ice core|antarctic|glacier|glacial|greenland|permafrost/,'ice'],
 [/dam[s ]|river|flood|water tower/,'river'],[/geothermal|volcan|eruption/,'volcano'],[/transport|road|vehicle|photovoltaic/,'road'],
 [/urban|cities|city|housing|infrastructure|park/,'urban'],[/land cover|elevation|mountain|subduction|tectonic|earthquake/,'mountain'],
 [/rainfall|precipitation|drought|arid/,'desert'],[/agricultur|crop|wheat|soil/,'farm'],[/wildfire|emissions/,'fire'],[/land use|land-use/,'land']
]
function photo(p){
 const title=p.title.toLowerCase()
 const name=gallery.find(([rule])=>rule.test(title))?.[1] || ['bay','coast','delta','glacier','lake','mountain','city','farm'][Array.from(p.doi).reduce((n,c)=>n+c.charCodeAt(0),0)%8]
 return `<img loading="lazy" width="180" height="144" src="images/${name}.jpg" alt="" title="主题配图 · NASA · ${esc(window.PHOTOS[name][0])}（非论文原图）">`
}
const dateSource = p=>p.dateSource || p.sources[0]
const dateType = p=>isPre(p)?(dateSource(p)==='arXiv'?'首次提交':'预印本发布'):dateSource(p)==='Crossref'&&p.online!==false?'在线发表':'发表日期'
function pubTime(p){
 return '<time datetime="'+esc(p.date)+'" title="'+dateType(p)+' · '+esc(dateSource(p))+'">'+icon('calendar')+(isPre(p)?'预印本 ':'发表 ')+esc(p.date)+'</time>'
}
function meta(p,compact=true){
 const src=journals[p.journal]
 const name=venue(p)
 const brand=isCore(p)||p.journal==='other'||name===src?'':src+' · '
 const text=brand+name+(p.version?' '+p.version:'')
 return '<div class="meta"><span style="--color:'+(categories[p.journal]||'#266a65')+'" title="'+esc(text)+'"><i class="dot"></i>'+esc(text)+'</span>'+(compact?pubTime(p):'')+'</div>'
}
function dateBox(p){
 const other=Object.entries(p.publicationDates||{}).filter(([src,day])=>day!==p.date)
 return `<div class="publication">
 <div><strong>${icon('calendar')}${dateType(p)}</strong><time datetime="${esc(p.date)}">${dayLabel(p.date)}</time></div>
 <div><strong>首次入库</strong><time datetime="${esc(p.firstSeen)}">${dayLabel(p.firstSeen)}</time></div>
 <small>日期来源 · ${esc(dateSource(p))}${other.length?'　其他记录 · '+other.map(([src,day])=>esc(src)+' '+esc(day)).join('、'):''}</small>
 </div>`
}
const bookmark=p=>`<button data-save="${p.doi}" class="bookmark square ${saved.has(p.doi)?'marked':''}" aria-label="${saved.has(p.doi)?'取消收藏':'收藏论文'}" title="${saved.has(p.doi)?'取消收藏':'收藏论文'}">${icon('save')}</button>`
const badges=p=>(isPre(p)?'<span class="tag pre">预印本</span>':p.kind==='conference'?'<span class="tag pre">会议论文</span>':'')+p.tags.map(t=>`<span class="tag">${t}</span>`).join('')
function card(p){
 const a=p.analysis
 const hasCode=p.links?.some(r=>['code','both'].includes(r.kind))
 return `<article data-paper="${p.doi}">${photo(p)}<div class="copy">
 ${meta(p)}${bookmark(p)}
 <h2><button data-open="${p.doi}">${esc(a?.title||p.title)}</button></h2>
 <p>${esc(a?.summary||(p.notice?'期刊更正或撤回通知，请以出版方说明为准。':pendingText(p)))}</p>
 <div class="bottom">${badges(p)}
 ${p.outline?'<span class="miniClaim">'+p.outline.claims.length+' 条论点</span>':''}${p.material?.figures.length?'<span class="miniClaim">图解 '+guided(p)+' / '+p.material.figures.length+'</span>':''}
 ${hasData(p)?`<button class="resource" data-res="${p.doi}">${icon(hasCode?'code':'db')}${hasCode?'数据与代码':'资源链接'} · ${p.links.length}</button>`:''}
 <button class="read" data-open="${p.doi}">${area==='db'?'查看资源':a?'查看解读':'查看详情'}${icon('arrow')}</button>
 </div></div></article>`
}
function render(first=true){
 if(first) page=1
 shortcuts()
 const q=$('#q').value.toLowerCase().trim().split(/\s+/).filter(Boolean)
 result=papers.filter(p=>{
  if(!rowsForScope(p)||filter.journals.size&&!filter.journals.has(p.journal)||filter.tags.size&&!p.tags.some(t=>filter.tags.has(t)))return false
  if(filter.kind==='core'&&!isCore(p)||filter.kind==='preprint'&&!isPre(p)||filter.kind==='journal'&&(isPre(p)||p.kind==='conference')||filter.venue&&filter.venue!==venue(p))return false
  if(filter.guided&&!guided(p)||filter.pending&&(completed(p)||p.notice))return false
  if(filter.figures&&!hasFigures(p)||filter.appendix&&!p.appendix||filter.outline&&!p.outline)return false
  if(filter.data&&!hasData(p)||filter.reading&&!p.analysis)return false
  if(filter.days>0&&Date.parse(today)-Date.parse(p.date)>=filter.days*86400000)return false
  if(filter.days===-1&&(filter.from&&p.date<filter.from||filter.until&&p.date>filter.until))return false
  if(!q.length)return true
  const haystack=[p.title,p.doi,p.date,journals[p.journal],p.venue,p.publisher,p.issn,p.arxivId,p.journalDoi,p.category,p.pii,isPre(p)?'预印本':'',p.journal==='elsevier'?'爱思唯尔 爱斯维尔 爱思维尔 ScienceDirect':'',p.outline?.question,...(p.material?.figures||[]).flatMap(f=>[f.title,...Object.values(f.guide||{})]),...(p.outline?.claims||[]).flatMap(c=>[c.claim,c.method]),...p.tags,...Object.values(p.analysis||{}),...p.links?.map(l=>l.label+' '+l.url)||[],notes[p.doi]].join(' ').toLowerCase()
  return q.every(k=>haystack.includes(k))
 })
 const order=$('#sort').value
 if(order==='analysis')result.sort((a,b)=>Number(!!b.analysis)-Number(!!a.analysis)||Number(!!b.outline)-Number(!!a.outline))
 if(order==='data')result.sort((a,b)=>(b.links?.length||0)-(a.links?.length||0))
 if(order==='match')result.sort((a,b)=>b.tags.length-a.tags.length)
 if(order==='added')result.sort((a,b)=>b.firstSeen.localeCompare(a.firstSeen))
 const numPages=Math.max(1,Math.ceil(result.length/pageSize))
 page=Math.min(page,numPages)
 $('#modes').innerHTML=area==='save'?`<strong>已收藏 ${result.length} 篇</strong>`:['relevant','all'].map((v,i)=>`<button data-mode="${v}" class="${scope===v?'active':''}">${i?'全部题录':'方向相关'}${scope===v?`<small>${result.length}</small>`:''}</button>`).join('')
 $('#list').classList.toggle('active',view==='list')
 $('#grid').classList.toggle('active',view==='grid')
 $('#papers').className=view
 $('#papers').innerHTML=result.slice((page-1)*pageSize,page*pageSize).map(card).join('')||`<div class="empty">${icon('book')}<h3>${area==='save'&&!saved.size?'还没有收藏论文':'没有匹配的论文'}</h3><p>${area==='save'&&!saved.size?'点击论文右上角的书签，即可保存到这里。':'最近收录的发表日期为 '+latest+'，可以试试其他日期或筛选条件。'}</p><button class="solid" data-action="${area==='save'&&!saved.size?'home':'reset'}">${area==='save'&&!saved.size?'浏览论文':'清除筛选'}</button></div>`
 $('#pager').innerHTML=numPages>1?`<button data-page="${page-1}" ${page===1?'disabled':''}>上一页</button>第 ${page} / ${numPages} 页<button data-page="${page+1}" ${page===numPages?'disabled':''}>下一页</button>`:''
 $('#hint').textContent=area==='db'?'链接来自论文声明或数据仓库。部分资源需要注册、许可或向作者申请。':''
}

const kinds={data:'数据',code:'代码',both:'数据和代码',project:'项目仓库',related:'关联资料'}
function guide(link){
 const url=link.url.toLowerCase()
 if(url.includes('zenodo'))return [link.kind==='both'?'Zenodo · 复现材料':'Zenodo','打开记录，确认版本，在 Files 中按需下载，或选择 Download all。']
 if(url.includes('figshare'))return ['Figshare','在预览下方选择文件，或用 Download all 下载整个版本。']
 if(url.includes('github.com')||url.includes('gitlab.com'))return ['代码仓库','优先找与论文对应的 Releases 或标签。可用 Code → Download ZIP，先读 README 和许可。']
 if(url.includes('pangaea'))return ['PANGAEA','阅读元数据和许可，选择数据表或压缩包下载。']
 if(url.includes('geofabrik.de'))return ['OpenStreetMap · Geofabrik','按研究国家或地区选择 .osm.pbf 或 Shapefile，注意历史边界和数据日期。']
 if(url.includes('millionneighborhoods'))return ['Million Neighborhoods','按国家和地理范围选择社区边界及指标文件。']
 if(url.includes('earth-search'))return ['Earth Search · STAC','使用 STAC 客户端选择集合，再按研究区范围检索并下载所需栅格瓦片。']
 if(url.includes('naturalearthdata'))return ['Natural Earth','进入 Downloads，按比例尺选择矢量边界或栅格。']
 if(url.includes('datadryad')||url.includes('/10.5061'))return ['Dryad','在 Data files 中按版本下载数据和说明文件。']
 if(url.includes('codeocean')||url.includes('10.24433'))return ['Code Ocean','核对计算环境与许可，登录后查看可运行的 Capsule 和可下载文件。']
 if(url.includes('10.7910')||url.includes('dataverse'))return ['Dataverse','在 Files 中选择文件并确认使用条款，受限文件需申请。']
 if(url.includes('ncbi.nlm.nih.gov'))return ['NCBI','按项目编号核对数据类型和访问权限。']
 if(url.includes('orbis'))return ['Orbis','商业数据库，先核对所在机构授权。']
 return [new URL(link.url).hostname,'进入来源页，按研究时间范围核对版本、许可和下载选项。']
}
const external=(url,text)=>/^https?:\/\/[^/]/i.test(url)?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)}${icon('external')}</a>`:''
function resources(p){
 const article=isCore(p)?'https://www.nature.com/articles/'+p.doi.split('/')[1]:primary(p)
 const messages=[p.request&&'部分材料需向作者申请。',p.restricted&&'声明中有访问限制，请核对授权范围。',p.supplement&&'文中提及源数据或补充材料，可在文章页查找 Source data 或 Supplementary information。'].filter(Boolean)
 return `<section id="resources"><h3>${icon('db')}数据与代码</h3>
 ${messages.length?`<p class="note">${messages.join('')}</p>`:''}
 ${hasData(p)?p.links.map(link=>{
   const [name,how]=guide(link)
   return `<div class="linkbox"><b>${kinds[link.kind]} · ${esc(name)}</b><small>${esc(link.source)}</small>
   ${link.label?`<div>${esc(link.label)}</div>`:''}${external(link.url,link.url)}<p>${how}</p></div>`
 }).join(''):'<p>暂未提取到独立资源链接。请按下方入口核对原文声明，这不代表作者未共享数据。</p>'}
 <div class="evidence">${isCore(p)?external(article+'#data-availability','原文数据声明')+external(article+'#code-availability','代码声明')+external(article+'#supplementary-information','补充材料'):external(article,isPre(p)?'预印本原文':'核对原文与补充材料')}
 ${p.pii?external('https://www.sciencedirect.com/science/article/pii/'+p.pii,'ScienceDirect 原文'):''}
 ${p.arxivId?external('https://arxiv.org/pdf/'+p.arxivId+(p.version||''),'arXiv PDF'):''}
 ${p.pmc?external('https://europepmc.org/articles/'+p.pmc,'Europe PMC 全文页'):''}</div>
 <small>链接指向作者或仓库提供的入口，下载说明按平台生成。文件内容与可复现性需自行核对。</small></section>`
}
// The figure URL and evidence number come from the paper parser, never the model.
function hasFigures(p){return !!p.material?.figures.some(f=>f.images.length)}
function claimRows(p){
 if(p.outline?.claims?.length)return p.outline.claims
 if(p.analysis)return [{claim:p.analysis.summary,method:p.analysis.method,source:'摘要级导读 · 等待分论点核对'}]
 return []
}
function readingMap(p){
 const o=p.outline,a=p.analysis,sections=p.material?.headings||[]
 const branch=(id,label,text,method='')=>'<button data-jump="'+id+'"><b>'+esc(label)+'</b><span>'+esc(text)+'</span>'+(method?'<small>方法 · '+esc(method)+'</small>':'')+'</button>'
 return '<section id="mind"><h3>'+icon('layers')+'写作思维导图</h3>'+
 '<small>根据可用材料梳理的论证顺序。点击节点可定位原文线索。</small>'+
 '<div class="tree"><strong>'+esc(o?.question||a?.title||p.title)+'</strong><div>'+
 (o?branch('question','提出问题',o.gap):'')+
 (a?branch('approach','研究设计',a.method):'')+
 claimRows(p).map((c,i)=>branch('point'+i,'论证 '+(i+1),c.claim,o?c.method:'')).join('')+
 (a?branch('approach','结论边界',a.limit):'')+
 (p.appendix?branch('appendix','补充论据',p.appendix.items[0].content):'')+
 (!a&&!o?sections.slice(0,14).map((t,i)=>branch('headings','章节 '+(i+1),t)).join(''):'')+
 '</div></div>'+(!a&&!o&&!sections.length?'<p>尚未取得足够的论证材料，暂时只能显示题名。</p>':'')+
 (sections.length?'<details id="headings"><summary>原文章节顺序 · '+sections.length+' 项</summary><ol>'+sections.map(t=>'<li>'+esc(t)+'</li>').join('')+'</ol></details>':'')+'</section>'
}
function argumentView(p){
 const o=p.outline,a=p.analysis
 return '<section id="question"><h3>'+icon('compass')+'科学问题</h3>'+
 '<p class="researchQ">'+esc(o?.question||(a?.title?.endsWith('？')?a.title:a?'研究主题 · '+a.title:'仅凭题名无法准确提炼科学问题。'))+'</p>'+
 (o?'<p>'+esc(o.gap)+'</p><small>依据 · '+esc(o.basis)+'，由模型提炼，需与原文核对。</small>':a?'<small>现有导读只概括主结论，分论点待核对。</small>':'')+'</section>'+
 '<section id="arguments"><h3>'+icon('list')+'论点、方法与证据</h3>'+
 (claimRows(p).map((c,i)=>'<div class="point" id="point'+i+'"><strong><em>'+String(i+1).padStart(2,'0')+'</em>'+esc(c.claim)+'</strong><p><b>方法</b>'+esc(c.method)+'</p>'+(c.evidence?'<p><b>证据</b>'+esc(c.evidence)+'</p>':'')+'<small>'+esc(c.source)+'</small></div>').join('')||
 '<p>缺少可核实的解读。可先打开原文查看结果与方法。</p>')+'</section>'
}
function figureGuide(p,f){
 const g=f.guide
 if(!g)return '<p class="guideWait">'+esc(pendingText(p,'figure'))+'</p>'
 const row=(k,v)=>'<div><dt>'+k+'</dt><dd>'+esc(v)+'</dd></div>'
 const files=p.material.files.filter(x=>/source data|source file/i.test(x.name))
 return '<div class="figGuide"><div class="basis">图 '+esc(f.number)+' 解读 · 依据'+esc(g.basis)+'</div><p>'+esc(g.reading)+'</p>'+
 '<dl>'+row('用的数据',g.data)+row('作者方法',g.method)+'</dl>'+
 '<h4>如何重绘这张图 <small>AI 建议，未经实测</small></h4><ol>'+
 [g.prepare,g.plot,g.check].map((t,i)=>'<li><b>'+['准备','重绘','核验'][i]+'</b>'+esc(t)+'</li>').join('')+'</ol>'+
 '<div class="evidence">'+files.map(x=>external(x.url,'论文源数据 · '+x.name)).join('')+
 '<button data-jump="resources">查看本文数据与代码 '+icon('arrow')+'</button></div></div>'
}
function visualEvidence(p){
 const m=p.material, figures=m?.figures||[], files=m?.files||[], app=p.appendix
 const link=p.pii?'https://www.sciencedirect.com/science/article/pii/'+p.pii:p.arxivId?'https://arxiv.org/pdf/'+p.arxivId+(p.version||''):m?.pdf||m?.url||primary(p)
 const imgs=figures.map(f=>'<figure><figcaption><strong>图 '+esc(f.number)+'</strong> '+esc(f.title)+'</figcaption>'+
 f.images.map((url,i)=>'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer"><img class="originalFig" loading="lazy" decoding="async" referrerpolicy="no-referrer" alt="图 '+esc(f.number)+' · 打开原图" src="'+esc(url)+'"></a>').join('')+
 '<div class="evidence">'+external(f.url,'定位原文图注')+f.images.map((url,i)=>external(url,'打开原图'+(f.images.length>1?' '+(i+1):''))).join('')+'</div>'+figureGuide(p,f)+'</figure>').join('')
 return '<section id="visuals"><h3>'+icon('grid')+'原图与逐图解读'+(figures.length?' · '+guided(p)+' / '+figures.length:'')+'</h3>'+
 (imgs?'<small>图片来自 '+external(m.url,m.source)+' 的论文页面，点击图片放大。解读依据公开图注及可定位的正文，未直接分析图片像素。请对照原图及许可。'+(m.license?external(m.license,'文章许可'):'')+'</small>'+imgs:
 '<p>未从可读取的页面取得图号与原图。'+external(link,'在论文中查看图表')+'</p>')+
 '</section><section id="appendix"><h3>'+icon('book')+'附录与补充材料</h3>'+
 (app?'<p class="note">以下为模型根据 '+app.sampled+(app.pdf?' 个有文字的 PDF 页面节选':' 个文内附录节选')+' 归纳的重点。图像、公式和未读取的页面需对照原件。</p>'+
 app.items.map(it=>'<div class="appRow">'+external(app.pdf?app.pdf+'#page='+it.n:files.filter(f=>f.inline)[it.n-1]?.url||link,app.pdf?'第 '+it.n+' 页':'附录 '+it.n)+'<span>'+esc(it.content)+'</span></div>').join(''):
 files.length?'<p>已找到附件或文内附录，下方可直接核对原件。内容摘要尚未完成。</p>':'<p>暂未取得可读的附录目录，无法判断作者是否提供了附件。'+external(link,'核查原文')+'</p>')+
 (files.length?'<details open><summary>原文附件与附录 · '+files.length+' 项</summary>'+files.map(f=>'<div class="fileRow">'+external(f.url,f.name||'附件')+(f.pages?' · PDF 共 '+f.pages+' 页':'')+'</div>').join('')+'</details>':'')+'</section>'
}
function contents(p){
 return '<div class="jumpbar">'+[['question','科学问题'],['arguments','论点与方法'],['mind','思维导图'],['visuals','图解'+(p.material?.figures.length?' '+p.material.figures.length:'')],['appendix','附录'],['resources','数据']].map(([id,name])=>'<button data-jump="'+id+'">'+name+'</button>').join('')+'</div>'
}
function writeDetails(p,lines){
 const o=p.outline
 if(o)lines.push('## 科学问题',o.question,o.gap,'依据 · '+o.basis)
 const claims=claimRows(p)
 claims.forEach((c,i)=>lines.push('### 论点 '+(i+1)+' · '+c.claim,'方法 · '+c.method,c.evidence?'证据 · '+c.evidence:'',c.source))
 if(p.analysis)lines.push('## 写作思维导图',['- '+(o?.question||p.analysis.title),'  - 研究设计 · '+p.analysis.method,...claims.map(c=>'  - '+c.claim+'\n    - '+c.method),'  - 证据边界 · '+p.analysis.limit].join('\n'))
 if(p.material)lines.push('## 原文图表与附录',p.material.url,...p.material.figures.map(f=>'图 '+f.number+' · '+f.title+' '+f.url+'\n'+f.images.join('\n')),...p.material.files.map(f=>f.name+' '+f.url))
 for(const f of p.material?.figures||[]){
  const g=f.guide
  if(g)lines.push('### 图 '+f.number+' · '+g.reading,'依据 · '+g.basis,'用的数据 · '+g.data,'作者方法 · '+g.method,'重绘建议（未经实测）','1. 准备 · '+g.prepare,'2. 重绘 · '+g.plot,'3. 核验 · '+g.check,f.url)
 }
 if(p.appendix)lines.push(...p.appendix.items.map(x=>(p.appendix.pdf?'第 '+x.n+' 页':'附录 '+x.n)+' · '+x.content))
}
modal.addEventListener('click',e=>{
 const b=e.target.closest('[data-jump]')
 if(!b)return
 const dest=modal.querySelector('#'+b.dataset.jump)
 if(!dest)return
 if(dest.tagName==='DETAILS')dest.open=true
 dest.scrollIntoView({block:'start'})
})
modal.addEventListener('error',e=>{if(e.target.matches?.('img.originalFig'))e.target.hidden=true},true)

function detail(p,focus=false){
 const a=p.analysis
 const body=`<div class="intro">${meta(p,false)}<h2 id="dialogtitle">${esc(a?.title||p.title)}</h2>
 ${a?`<div class="original">${esc(p.title)}</div>`:''}
 ${dateBox(p)}
 ${isPre(p)?'<p class="preNotice">预印本 · 此版本可能尚未经过同行评审。'+(p.category?' 分类 '+esc(p.category):'')+(p.updatedAt?' · 最近修订 '+esc(p.updatedAt):'')+'</p>':''}
 ${p.journalDoi?'<div class="evidence">'+external('https://doi.org/'+p.journalDoi,'关联期刊版 · '+p.journalDoi)+'</div>':''}
 <div class="evidence">${external(primary(p),p.arxivId?'arXiv · '+p.arxivId:'原文 · '+p.doi)}${p.material?.pdf?external(p.material.pdf,'论文 PDF'):''}<button data-action="export">${icon('download')}导出笔记</button></div>
 <div class="badges">${badges(p)}</div></div>
 ${contents(p)}
 ${a?`<section class="summary"><strong>一句话读懂</strong><p>${esc(a.summary)}</p></section>
 <section id="approach"><h3>${icon('layers')}研究思路</h3><p>${esc(a.method)}</p></section>
 <section><h3>${icon('bulb')}反直觉之处</h3><p>${esc(a.surprise)}</p><p class="caution"><b>证据边界</b>　${esc(a.limit)}</p></section>`:
 `<section><p>${p.notice?'这是期刊通知，详情以原文为准。':esc(pendingText(p))}</p></section>`}
 ${argumentView(p)}
 ${readingMap(p)}
 ${visualEvidence(p)}
 ${resources(p)}
 ${a?`<section><h3>${icon('check')}复现建议</h3><small>以下是建议的起步步骤，未经独立复现。勾选可记录进度。</small>
 ${a.steps.map((step,i)=>`<label class="step"><input type="checkbox" data-step="${i}" ${stages[p.doi]?.includes(i)?'checked':''}><span>${esc(step)}</span></label>`).join('')}</section>
 <section class="idea"><h3>${icon('compass')}延伸问题</h3><p>${esc(a.idea)}</p></section>`:''}
 <section><h3>${icon('pen')}我的笔记</h3>
 <textarea maxlength="12000" id="notes" aria-label="我的笔记" placeholder="记下准备试验的区域、方法或数据…">${esc(notes[p.doi])}</textarea><small>自动保存到当前浏览器，不会公开上传。</small></section>
 <section class="provenance">${a?'AI 导读依据 · '+esc([p.basis,p.outline?.basis].filter(Boolean).join(' · '))+'<br>':''}题录来源 · ${p.sources.map(esc).join(' / ')}<br>
 匹配依据 · ${p.matches.map(esc).join('、')||'论文题录'}</section>`
 openPanel(body,p)
 if(focus) $('#resources').scrollIntoView({block:'start'})
}
let current=null
function openPanel(body,p=null){
 current=p
 modal.querySelector('.panel').innerHTML=`<div class="modalbar"><span>${p?'论文详情':'追踪记录'}</span>${p?pubTime(p)+bookmark(p):''}<button class="square" aria-label="关闭" data-action="close">${icon('close')}</button></div><div class="content">${body}</div>`
 modal.setAttribute('aria-labelledby','dialogtitle')
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
function info(){
 const table=core.map(j=>'<tr><td>'+journals[j]+'</td>'+['Crossref','Europe PMC','OpenAlex'].map(s=>'<td>'+(feed.health[j]?.[s]??'未返回')+'</td>').join('')+'</tr>').join('')
 const extended=Object.entries(feed.health.expanded||{}).map(([q,n])=>'<tr><td>'+esc(q)+'</td><td>'+(n??'暂不可用')+'</td></tr>').join('')
 const sd=feed.health.scienceDirect
 openPanel(`<h2 id="dialogtitle">更新与来源</h2><p>北京时间 ${date} ${checked} 检查，本轮新入库 ${feed.added} 条。累计 ${papers.length} 条，其中 ${papers.filter(isPre).length} 篇预印本，${papers.filter(p=>p.analysis).length} 篇含中文导读，${papers.filter(p=>p.outline).length} 篇有逐条论点，${papers.filter(hasFigures).length} 篇有原图，${papers.filter(p=>p.appendix).length} 篇有附录导读。</p>
 <section><h3>新增期刊与专题检索</h3><p>${feed.expandedStart||feed.start} 至 ${date}，按 ${feed.catalogSize||0} 个期刊 ISSN 和跨刊关键词查询。下表是各批合并前的记录数，部分来源可能重叠。没有返回数据的来源保留历史记录。</p>
 ${sd?'<p>ScienceDirect 原文链接通过 Crossref 文章编号或订阅源匹配。本轮新增 '+sd.matched+' 个入口，其中 '+(sd.crossrefVerified??sd.crossref??0)+' 个经 Crossref 编号核验。读取了 '+sd.feeds+' 个订阅源，'+sd.failed+' 个未返回。</p>':''}
 <table><thead><tr><th>来源与查询</th><th>结果</th></tr></thead><tbody>${extended}</tbody></table>
 <h3>原四刊 · ${feed.start} 至 ${date}</h3>
 <table><thead><tr><th>期刊</th><th>Crossref</th><th>Europe PMC</th><th>OpenAlex</th></tr></thead><tbody>${table}</tbody></table>
 <p>同一 DOI 合并。预印本保留自己的发布日期与版本，若有正式版 DOI 则另行关联。原四刊保留未筛选题录，扩展来源筛选地学方向。精读覆盖所有已收录论文，更正等通知单列。每五个精读名额中，前四个按发表日期从新到旧，第五个从最早的待处理论文中选取。未获得摘要或正文的记录保留在队列，按计划重试。已发现的图号单独统计，未公开的图片不计入图解分母。</p>
 <p>复现建议与延伸问题由模型提出。公开资源来自论文声明、摘要或元数据关联，部分仓库需要登录或申请权限。</p></section>
 <section><h3>主题配图</h3><p>列表配图来自 NASA 影像库。详情页的论文原图来自论文发布页，保留原图及图注入口。横幅为程序绘制的示意山景。</p>
 <div class="credits">${Object.values(window.PHOTOS).map(([name,url])=>external(url,name)).join('')}</div></section>`)
}
function exportNote(p){
 const a=p.analysis
 const lines=['# '+(a?.title||p.title),p.title,venue(p),isPre(p)?'预印本':'',dateType(p)+' · '+p.date+'（'+dateSource(p)+'）','首次入库 · '+p.firstSeen,primary(p),p.journalDoi?'关联版本 https://doi.org/'+p.journalDoi:'']
 if(a)lines.push('AI 导读依据 · '+[p.basis,p.outline?.basis].filter(Boolean).join(' · '),a.summary,'## 研究思路',a.method,'## 反直觉之处',a.surprise,a.limit,'## 延伸问题',a.idea,'## 复现建议',...a.steps.map((t,i)=>'- ['+(stages[p.doi]?.includes(i)?'x':' ')+'] '+t))
 writeDetails(p,lines)
 lines.push('## 数据与代码',...Array.from($('#resources').querySelectorAll('.linkbox'),el=>el.innerText),...Array.from($('#resources .evidence').querySelectorAll('a'),el=>el.textContent+' '+el.href),'## 我的笔记',notes[p.doi]||'')
 const el=document.createElement('a')
 el.href=URL.createObjectURL(new Blob([lines.join('\n\n')],{type:'text/markdown;charset=utf-8'}))
 el.download=p.doi.replace(/[^a-z0-9_.-]/ig,'_')+'.md'
 el.click()
 setTimeout(()=>URL.revokeObjectURL(el.href),500)
}
function reset(){
 filter=init(); $('#q').value='';sidebar();render()
}
function setArea(a){
 area=a;scope='relevant';header();reset()
}
function closePanel(){
 modal.close()
 history.replaceState(null,'',location.href.split('#')[0])
}
function openHash(){
 const p=papers.find(p=>'#'+p.doi===location.hash)
 if(p)detail(p,area==='db')
 else if(modal.open)modal.close()
}
$('#status').onclick=info
$('#sources').onclick=info
$('#options').onclick=()=>document.body.classList.add('filtering')
$('#shade').onclick=()=>document.body.classList.remove('filtering')
$('#q').oninput=()=>render()
$('#sort').onchange=()=>render()
$('#filters').onchange=e=>{
 const el=e.target,k=el.dataset.filter
 if(k==='journals'||k==='tags'){
  filter[k][el.checked?'add':'delete'](el.value)
  if(k==='journals'){filter.kind='';filter.venue='';sidebar()}
 }else if(el.id==='venue')filter.venue=el.value
 else if(k){filter[k]=el.checked;if(k==='reading'&&el.checked){filter.pending=false;sidebar()}}
 else if(el.id==='days'){filter.days=Number(el.value);sidebar()}
 else if(el.id==='from'||el.id==='until')filter[el.id]=el.value
 render()
}
modal.oncancel=e=>{e.preventDefault();closePanel()}
modal.onclick=e=>{if(e.target===modal&&e.clientX<modal.getBoundingClientRect().left)closePanel()}
modal.oninput=e=>{
 if(e.target.id==='notes'){
  notes[current.doi]=e.target.value
  put('notes',notes)
 }
 if(e.target.dataset.step!=null){
  const step=Number(e.target.dataset.step)
  const val=new Set(stages[current.doi])
  val[e.target.checked?'add':'delete'](step)
  stages[current.doi]=Array.from(val)
  put('steps',stages)
 }
}
window.addEventListener('hashchange',openHash)
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')document.body.classList.remove('filtering')
 if(e.key==='/'&&!modal.open&&e.target.tagName!=='INPUT'){e.preventDefault();$('#q').focus()}
})
document.addEventListener('click',e=>{
 const btn=e.target.closest('button')
 if(!btn&&!e.target.closest('article'))return
 const d=btn?.dataset||{}
 if(d.save){
  const yes=!saved.has(d.save)
  saved[yes?'add':'delete'](d.save)
  put('saved',Array.from(saved))
  header();sidebar();render(false)
  if(modal.open)btn.outerHTML=bookmark(current)
  notify(yes?'已加入我的收藏':'已取消收藏')
 }else if(d.coverage){
  scope='all';filter=init();$('#q').value='';$('#sort').value='date'
  if(d.coverage==='latest'){filter.days=-1;filter.from=filter.until=feed.progress.latest}
  if(d.coverage==='all')filter.outline=true
  if(d.coverage==='guided')filter.guided=true
  if(d.coverage==='pending')filter.pending=true
  sidebar();render();$('.toolbar').scrollIntoView({block:'start'})
 }else if(d.quick!=null){
  if(['reading','outline','figures','appendix','guided','pending'].includes(d.quick)){
   filter[d.quick]=!filter[d.quick]
   if(d.quick==='pending'&&filter.pending)filter.reading=filter.outline=false
   if(['reading','outline'].includes(d.quick)&&filter[d.quick])filter.pending=false
  }
  else{
   filter.journals.clear();filter.venue='';filter.kind=''
   if(['elsevier','arxiv'].includes(d.quick))filter.journals.add(d.quick)
   else filter.kind=d.quick
  }
  sidebar();render()
 }else if(d.area)setArea(d.area)
 else if(d.mode){scope=d.mode;sidebar();render()}
 else if(d.page){page=Number(d.page);render(false);$('.toolbar').scrollIntoView({block:'start'})}
 else if(btn?.id==='list'||btn?.id==='grid'){view=btn.id;put('view',view);render(false)}
 else if(d.action==='reset')reset()
 else if(d.action==='home')setArea('news')
 else if(d.action==='info')info()
 else if(d.action==='close')closePanel()
 else if(d.action==='export')exportNote(current)
 else if(d.action==='done')document.body.classList.remove('filtering')
 else if(e.target.closest('article')){
  const doi=e.target.closest('article').dataset.paper
  history.pushState(null,'','#'+doi)
  detail(papers.find(p=>p.doi===doi),d.res||area==='db')
 }
})
header();sidebar();render();openHash()
})()
