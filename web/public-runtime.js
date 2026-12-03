'use strict';
// Public hosting adapter. Official read models are bundled; visitor research stays on this device.
const publicBundle=fetch(new URL('public-data.json',document.baseURI)).then(r=>{if(!r.ok)throw Error('공개 자료를 불러오지 못했습니다.');return r.json();});
const publicPath=()=>{const path=location.hash.slice(1).split('?')[0];return path.startsWith('/')?path:'/dashboard';};
const publicSearch=()=>location.hash.includes('?')?'?'+location.hash.split('?').slice(1).join('?'):'';
const publicHref=path=>new URL('./',document.baseURI).href+'#'+path;
const publicResearchKey='kotra-public-research-v1';
const publicNotebook=()=>{try{return JSON.parse(localStorage.getItem(publicResearchKey))||{items:[],reports:[]};}catch{throw Error('이 브라우저의 조사 저장소를 읽을 수 없습니다.');}};
function publicStore(value){try{localStorage.setItem(publicResearchKey,JSON.stringify(value));}catch{throw Error('브라우저 저장 공간이 부족합니다. 자료를 내보낸 뒤 다시 시도하세요.');}}
const publicId=()=>crypto.randomUUID().replaceAll('-','');
async function publicRead(url){
 const data=await publicBundle,c=data.catalog,u=new URL(url,location.origin),p=u.searchParams,path=u.pathname;
 if(path==='/api/supply-chain/catalog')return c;
 if(path==='/api/supply-chain/company')return publicCompany(c,p.get('id'));
 if(path==='/api/supply-chain/network'||path==='/api/workspace/network')return publicGraph(c,p);
 if(path==='/api/supply-chain/ecosystem')return publicGraph(c,p,true);
 if(path==='/api/supply-chain/product'){const product=data.products[p.get('id')];if(!product)throw Error('품목을 찾지 못했습니다.');return product;}
 if(path==='/api/supply-chain/activity')return {rows:data.activity.filter(e=>(!p.get('region')||e.location_ref===p.get('region'))&&(!p.get('company')||e.company_ids?.includes(p.get('company'))))};
 if(path==='/api/supply-chain/calendar')return data.calendar;
 if(path==='/api/supply-chain/event'){const event=data.events[p.get('id')];if(!event)throw Error('사건을 찾지 못했습니다.');return event;}
 if(path==='/api/workspace/events'){let rows=data.news.rows;const q=(p.get('q')||'').toLowerCase(),scope=p.get('scope')||'all',cutoff=new Date(data.calendar.as_of);cutoff.setUTCDate(cutoff.getUTCDate()-30);const since=cutoff.toISOString().slice(0,10);rows=rows.filter(e=>(!q||(e.title+' '+(e.description||'')).toLowerCase().includes(q))&&(!p.get('source')||e.source===p.get('source'))&&(scope==='all'||(scope==='recent'?(e.published_at||e.occurred_at||'')>=since:(e.published_at||e.occurred_at||'')<since)));const offset=Math.max(0,Number(p.get('offset')||0)),limit=Math.min(100,Math.max(1,Number(p.get('limit')||50)));return {total:rows.length,rows:rows.slice(offset,offset+limit)};}
 if(path==='/api/workspace/event'){const event=data.news.rows.find(e=>e.id===p.get('id'));if(!event)throw Error('발표를 찾지 못했습니다.');return event;}
 if(path==='/api/workspace/boundaries')return data.boundaries[p.get('region')||'US-WA']||{ready:false};
 if(path==='/api/workspace/industries')return data.industryScopes;
 if(path==='/api/workspace/map'){
  const region=p.get('region'),records=region?(data.maps[region]?.markers||[]):Object.values(data.maps).flatMap(d=>d.markers||[]),seen=new Set();
  const markers=records.filter(r=>{const id=r.registry_id||[r.latitude,r.longitude,r.count].join('|');if(seen.has(id))return false;seen.add(id);return true;});
  return {markers,clusters:[],rows:markers.filter(r=>r.registry_id),total:markers.length,truncated:false,public_scope:'검토한 공식 시설 참조'};
 }
 if(path==='/api/workspace/facility'){const record=data.facilities[p.get('id')];if(!record)throw Error('시설 원문은 해당 기업의 시설 탭에서 열 수 있습니다.');return record;}
 if(path.startsWith('/api/workspace/research/')){
  const store=publicNotebook(),parts=path.split('/').filter(Boolean),kind=parts[3],id=parts[4];
  if(kind==='items')return {rows:store.items};
  if(kind==='reports'){if(!id)return {rows:store.reports};const r=store.reports.find(r=>r.id===id);if(!r)throw Error('이 브라우저에 저장된 보고서가 없습니다.');return r;}
 }
 throw Error('이 자료는 로컬 운영 환경에서 제공됩니다. 기업 상세의 공식 원문을 이용하세요.');
}
async function publicMutate(url,body,method='POST'){
 const data=await publicBundle,c=data.catalog,path=new URL(url,location.origin).pathname,store=publicNotebook(),parts=path.split('/').filter(Boolean),kind=parts[3],id=parts[4];
 if(kind==='analyze'){
  const rows=store.items.filter(i=>!i.deleted&&(body.item_ids||[]).includes(i.id));
  return {scope:'선택한 브라우저 저장 근거의 요약입니다. 새로운 거래·위험 판단을 생성하지 않습니다.',engine:'local_evidence',question:body.question,sections:rows.map(i=>({title:i.title,note:i.note,facts:[{text:i.snapshot.role||i.snapshot.profile?.overview||i.title,citations:JSON.parse(i.source_urls_json).map(url=>({url,title:i.title}))}]}))};
 }
 if(kind==='items'&&method==='POST'){
  const previous=store.items.find(i=>i.kind===body.kind&&i.entity_id===body.entity_id);if(previous){previous.deleted=0;publicStore(store);return {id:previous.id,existing:true};}
  let snapshot,title;
  if(body.kind==='sc_company'){snapshot=publicCompany(c,body.entity_id);title=snapshot.name;}
  else if(body.kind==='sc_relationship'){snapshot=c.relationships.find(e=>e.id===body.entity_id);if(!snapshot)throw Error('관계를 찾지 못했습니다.');title=scName(c,snapshot.from)+' · '+scName(c,snapshot.to);}
  else if(body.kind==='sc_product'){snapshot=data.products[body.entity_id];if(!snapshot)throw Error('품목을 찾지 못했습니다.');title=snapshot.product_name;}
  else if(body.kind==='sc_network'||body.kind==='sc_ecosystem'){
   const fields=body.entity_id.split('|'),ecosystem=body.kind==='sc_ecosystem',p=new URLSearchParams(ecosystem?{industry:fields[0]==='all'?'':fields[0],relation:fields[1],as_of:fields[2]}:{company:fields[0],hops:fields[1],direction:fields[2],relation:fields[3],as_of:fields[4]});
   snapshot=publicGraph(c,p,ecosystem);if(fields[ecosystem?3:5]==='hide_plans')snapshot.edges=snapshot.edges.filter(e=>!['planned','announced'].includes(e.realization));snapshot.relationships=snapshot.edges;title=ecosystem?'산업별 공급망':scName(c,snapshot.root)+' 공급망';
  }else if(body.kind==='event'){snapshot=data.events[body.entity_id];title=snapshot?.title;}
  else if(body.kind==='official_event'){snapshot=data.news.rows.find(e=>e.id===body.entity_id);title=snapshot?.title;}
  else if(body.kind==='facility'){snapshot=data.facilities[body.entity_id];title=snapshot?.name;}
  else throw Error('이 자료는 기업·제품·관계 상세에서 저장할 수 있습니다.');
  if(!snapshot||!title)throw Error('저장할 자료가 없습니다.');
  const sources=[...(snapshot.source_links||[]),...(snapshot.sources||[]),...(snapshot.evidence||[]),...(snapshot.relationships||[]).flatMap(e=>e.evidence||[])],urls=[...new Set(sources.map(s=>s.url).filter(u=>safeUrl(u)))];if(snapshot.source_url&&safeUrl(snapshot.source_url))urls.push(snapshot.source_url);
  const item={id:publicId(),kind:body.kind,entity_id:body.entity_id,title,snapshot:structuredClone(snapshot),snapshot_json:JSON.stringify(snapshot),source_urls_json:JSON.stringify(urls),note:'',tags:'',version:1,deleted:0};store.items.push(item);publicStore(store);return {id:item.id,existing:false};
 }
 if(kind==='items'&&method==='PATCH'){
  const item=store.items.find(i=>i.id===id);if(!item||body.version!==item.version)throw Error('저장 자료가 변경되었습니다. 목록을 다시 여세요.');
  for(const key of ['note','tags','deleted'])if(body[key]!==undefined)item[key]=body[key];item.version++;publicStore(store);return {id,version:item.version};
 }
 if(kind==='reports'&&method==='POST'){
  const items=store.items.filter(i=>!i.deleted&&(body.item_ids||[]).includes(i.id));if(!items.length||items.length>50)throw Error('자료를 1~50개 선택하세요.');
  const doc={title:body.title,report_type:body.report_type,sections:items.map(i=>({heading:i.title,text:[i.snapshot.profile?.overview||i.snapshot.role||i.snapshot.description||i.title,i.note].filter(Boolean).join('\n\n')})),citations:items.flatMap(i=>JSON.parse(i.source_urls_json).map(url=>({url,title:i.title}))),tables:items.map(i=>({heading:i.title,columns:['공급 기업','상대 기업','관계','제품'],rows:(i.kind==='sc_relationship'?[i.snapshot]:i.snapshot.relationships||[]).map(e=>[scName(c,e.from),scName(c,e.to),e.type_name,e.product||''])})).filter(t=>t.rows.length),charts:[],limitations:['공식 공개자료와 이 브라우저에 저장한 메모를 기준으로 작성했습니다.','기업 관계가 같은 제품·물량의 연속 이동이나 현재 공급 완료를 뜻하지 않습니다.']};
  const report={id:publicId(),title:body.title,report_type:body.report_type,version:1,document:doc};store.reports.push(report);publicStore(store);return {id:report.id,version:1};
 }
 if(kind==='reports'&&method==='PATCH'){
  const report=store.reports.find(r=>r.id===id);if(!report||report.version!==body.version)throw Error('보고서가 변경되었습니다. 다시 여세요.');
  report.title=body.title;report.document.title=body.title;report.document.sections=body.sections;report.version++;publicStore(store);return {id,version:report.version};
 }
 throw Error('공개 사이트에는 공유 자료를 수정하는 기능이 없습니다.');
}
async function publicDiscovery(kind,token){
 const data=await publicBundle,p=query(),q=(p.get('q')||'').trim().toLowerCase(),industry=p.get('industry')||'',c=data.catalog;
 title(kind==='facilities'?'기업 시설':'기업·산업 탐색','기업의 제품·공급사·고객사·시설과 공식 원문을 살펴보세요.');
 const rows=c.entities.filter(n=>(!q||[n.name,n.name_en,n.role,n.profile?.overview,...n.product_labels].join(' ').toLowerCase().includes(q))&&(!industry||n.industries.includes(industry)));
 if(token!==generation)return;
 $('view').innerHTML=`<form id="public-discovery" class="filterbar"><div class="field grow"><label for="public-q">기업·제품 검색</label><input id="public-q" name="q" value="${esc(p.get('q')||'')}" placeholder="예: NVIDIA, 바이오, 메모리"></div><div class="field"><label for="public-industry">산업</label><select id="public-industry" name="industry"><option value="">전체 산업</option>${c.industries.map(i=>`<option value="${i.industry_id}" ${i.industry_id===industry?'selected':''}>${esc(i.industry_name)}</option>`).join('')}</select></div><button class="primary">검색</button></form><div class="sc-company-grid">${rows.map(scCompanyCard).join('')||empty()}</div><section class="section-gap"><h2>산업별 연결</h2><div class="sc25-industry-grid">${scHomeIndustryCards(c,industry)}</div></section>`;
 $('public-discovery').onsubmit=e=>{e.preventDefault();navigate('/discovery?'+new URLSearchParams(new FormData(e.target)));};scBindCompanies($('view'));
}
async function publicMap(token){
 const data=await publicBundle,region=query().get('region')||'US-WA';if(token!==generation)return;
 title('시설과 사업장','공식 등록 좌표와 기업이 공개한 사업장 자료를 살펴보세요.');
 $('view').innerHTML=`<section class="panel"><div id="public-facility-map" style="height:470px"></div></section><section class="section-gap"><h2>기업별 사업장 원문</h2><div class="sc-company-grid">${data.catalog.entities.filter(n=>data.catalog.facilities.some(f=>[f.operator_company_id,f.owner_company_id,f.related_company_id].includes(n.id))).map(scCompanyCard).join('')}</div></section>`;
 if(window.L){const map=workspaceMap=L.map('public-facility-map').setView(region==='US-AK'?[63,-153]:[44,-120],5);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap contributors'}).addTo(map);const boundary=data.boundaries[region];if(boundary?.ready){const layer=L.geoJSON(boundary).addTo(map);map.fitBounds(layer.getBounds());}
 for(const r of data.maps[region]?.markers||[]){const url=r.registry_id?'https://frs-public.epa.gov/ords/frs_public2/fii_query_detail.disp_program_facility?p_registry_id='+encodeURIComponent(r.registry_id):null;L.circleMarker([r.latitude,r.longitude],{radius:r.count>1?7:5,color:'#367f9f',fillOpacity:.6}).bindPopup(`<strong>${esc(r.name||'시설 묶음')}</strong>${url?'<p>'+source(url,'EPA 시설 원문')+'</p>':''}`).addTo(map);}}
 scBindCompanies($('view'));
}
function publicReportHtml(doc){
 return '<!doctype html><html lang="ko"><meta charset="utf-8"><title>'+esc(doc.title)+'</title><style>body{font:16px/1.8 sans-serif;max-width:900px;margin:35px auto;padding:20px;color:#243b50}table{border-collapse:collapse;width:100%}td,th{padding:8px;border:1px solid #cbd5df;text-align:left}p{white-space:pre-wrap;overflow-wrap:anywhere}h2{margin-top:30px}@media print{body{margin:0}h2{break-after:avoid}tr{break-inside:avoid}}</style><h1>'+esc(doc.title)+'</h1>'+doc.sections.map(s=>'<h2>'+esc(s.heading)+'</h2><p>'+esc(s.text)+'</p>').join('')+(doc.tables||[]).map(t=>'<h2>'+esc(t.heading)+'</h2><table><tr>'+t.columns.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr>'+t.rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</table>').join('')+'<h2>출처</h2>'+doc.citations.map(c=>'<p><a href="'+esc(safeUrl(c.url))+'">'+esc(c.title)+'</a> '+esc(c.url)+'</p>').join('')+'<h2>자료 해석</h2>'+doc.limitations.map(t=>'<p>'+esc(t)+'</p>').join('')+'</html>';
}
function publicDownload(blob,name){const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);}
async function publicExport(id,format){
 const report=publicNotebook().reports.find(r=>r.id===id);if(!report)throw Error('보고서를 찾지 못했습니다.');
 if(format==='docx'){publicDownload(publicDocx(report.document),'kotra_report.docx');return;}
 const html=publicReportHtml(report.document);
 if(format==='pdf'){
  const area=document.createElement('section');area.id='public-print';area.innerHTML=html;document.body.append(area);window.print();area.remove();return;
 }
 publicDownload(new Blob([html],{type:'text/html;charset=utf-8'}),'kotra_report.html');
}
function publicDocx(doc){
 const xmlEscape=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
 const paragraph=t=>'<w:p><w:r><w:t xml:space="preserve">'+xmlEscape(t)+'</w:t></w:r></w:p>';
 const body=paragraph(doc.title)+doc.sections.map(s=>paragraph(s.heading)+paragraph(s.text)).join('')+(doc.tables||[]).map(t=>paragraph(t.heading)+t.rows.map(r=>paragraph(r.join(' · '))).join('')).join('')+doc.citations.map(c=>paragraph(c.title+' '+c.url)).join('')+doc.limitations.map(paragraph).join('');
 const files={'[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>','_rels/.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>','word/document.xml':'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>'};
 return new Blob([publicZip(files)],{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
}
function publicZip(files){
 const encoder=new TextEncoder(),local=[],central=[];let offset=0;
 const header=n=>{const data=new Uint8Array(n);return [data,new DataView(data.buffer)];};
 const crc32=bytes=>{let c=0xffffffff;for(const b of bytes){c^=b;for(let i=0;i<8;i++)c=c&1?0xedb88320^(c>>>1):c>>>1;}return (c^0xffffffff)>>>0;};
 for(const [path,text]of Object.entries(files)){
  const name=encoder.encode(path),bytes=encoder.encode(text),crc=crc32(bytes),[a,v]=header(30+name.length);v.setUint32(0,0x04034b50,true);v.setUint16(4,20,true);v.setUint16(6,0x800,true);v.setUint32(14,crc,true);v.setUint32(18,bytes.length,true);v.setUint32(22,bytes.length,true);v.setUint16(26,name.length,true);a.set(name,30);local.push(a,bytes);
  const[b,w]=header(46+name.length);w.setUint32(0,0x02014b50,true);w.setUint16(4,20,true);w.setUint16(6,20,true);w.setUint16(8,0x800,true);w.setUint32(16,crc,true);w.setUint32(20,bytes.length,true);w.setUint32(24,bytes.length,true);w.setUint16(28,name.length,true);w.setUint32(42,offset,true);b.set(name,46);central.push(b);offset+=a.length+bytes.length;
 }
 const size=central.reduce((n,v)=>n+v.length,0),[end,w]=header(22);w.setUint32(0,0x06054b50,true);w.setUint16(8,central.length,true);w.setUint16(10,central.length,true);w.setUint32(12,size,true);w.setUint32(16,offset,true);
 const chunks=[...local,...central,end],result=new Uint8Array(offset+size+22);let at=0;for(const chunk of chunks){result.set(chunk,at);at+=chunk.length;}return result;
}
function publicStart(){
 document.querySelector('.skip').onclick=e=>{e.preventDefault();$('main').focus();$('main').scrollIntoView();};
 discovery=publicDiscovery;renderMap=publicMap;
 supplyView=async token=>{const d=await publicBundle;if(token!==generation)return;title('공급망 원문','기업·제품 관계를 뒷받침하는 공식 발표와 기업 자료입니다.');$('view').innerHTML='<section class="panel panel-pad">'+scSources([...d.catalog.entities.flatMap(n=>n.source_links||[]),...d.catalog.relationships.flatMap(e=>e.evidence||[])])+'</section>';};
 renderEconomy=async token=>publicDiscovery('companies',token);
 renderDashboard=async token=>renderSupplyHome(token);
 renderAdmin=async()=>{title('공개 자료 안내','이 사이트에는 운영자용 공유 데이터 수정 기능이 없습니다.');$('view').innerHTML='<section class="panel panel-pad"><h2>공식 원문으로 조사하기</h2><a href="'+publicHref('/discovery')+'">기업·제품 탐색</a></section>';};
 const oldResearch=renderResearch;renderResearch=async token=>{await oldResearch(token);if(token===generation){const p=document.createElement('p');p.className='note';p.textContent='조사 메모와 보고서는 이 브라우저에만 저장됩니다. 공유 링크로 다른 사람에게 공개되지 않습니다.';$('view').prepend(p);}};
 const fixLinks=()=>{document.querySelectorAll('a[href^="/"]').forEach(a=>{const value=a.getAttribute('href');if(/^\/(dashboard|discovery|supply-chain|research|companies|facilities|events|map|industries|regions)(\/|\?|$)/.test(value))a.href=publicHref(value);});document.querySelectorAll('a[href*="/export?format=pdf"]').forEach(a=>{if(a.textContent!=='PDF 인쇄·저장')a.textContent='PDF 인쇄·저장';a.removeAttribute('download');});};
 new MutationObserver(fixLinks).observe(document.body,{childList:true,subtree:true});fixLinks();
 document.addEventListener('click',e=>{const a=e.target.closest('a');if(!a)return;const u=new URL(a.href,location.href);if(u.pathname.includes('/api/workspace/research/reports/')&&u.pathname.endsWith('/export')){e.preventDefault();e.stopImmediatePropagation();publicExport(u.pathname.split('/').slice(-2)[0],u.searchParams.get('format')).catch(err=>notice(err.message,true));}},true);
 window.addEventListener('hashchange',()=>{if(renderedLocation!==publicPath()+publicSearch())render();});render();
}
