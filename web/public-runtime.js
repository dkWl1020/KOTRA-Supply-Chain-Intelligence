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
 if(path==='/api/supply-chain/investigation')return data.investigation;
 if(path==='/api/supply-chain/catalog')return c;
 if(path==='/api/supply-chain/company')return publicCompany(c,p.get('id'));
 if(path==='/api/supply-chain/network'||path==='/api/workspace/network')return publicGraph(c,p);
 if(path==='/api/supply-chain/ecosystem')return publicGraph(c,p,true);
 if(path==='/api/supply-chain/product'){const product=data.products[p.get('id')];if(!product)throw Error('품목을 찾지 못했습니다.');return product;}
 if(path==='/api/supply-chain/activity')return {rows:data.activity.filter(e=>(!p.get('region')||e.location_ref===p.get('region'))&&(!p.get('company')||e.company_ids?.includes(p.get('company'))))};
 if(path==='/api/supply-chain/policy-review')return data.policy_review||{items:[]};
 if(path==='/api/supply-chain/calendar')return data.calendar;
 if(path==='/api/supply-chain/event'){const event=data.events[p.get('id')];if(!event)throw Error('사건을 찾지 못했습니다.');return event;}
 if(path==='/api/workspace/events'){let rows=data.news.rows;const q=(p.get('q')||'').toLowerCase(),scope=p.get('scope')||'all',cutoff=new Date(data.calendar.as_of);cutoff.setUTCDate(cutoff.getUTCDate()-30);const since=cutoff.toISOString().slice(0,10);rows=rows.filter(e=>(!q||(e.title+' '+(e.description||'')).toLowerCase().includes(q))&&(!p.get('source')||e.source===p.get('source'))&&(scope==='all'||(scope==='recent'?(e.published_at||e.occurred_at||'')>=since:(e.published_at||e.occurred_at||'')<since)));const offset=Math.max(0,Number(p.get('offset')||0)),limit=Math.min(100,Math.max(1,Number(p.get('limit')||50)));return {total:rows.length,rows:rows.slice(offset,offset+limit)};}
 if(path==='/api/workspace/event'){const event=data.news.rows.find(e=>e.id===p.get('id'));if(!event)throw Error('발표를 찾지 못했습니다.');return event;}
 if(path==='/api/workspace/boundaries')return data.boundaries[p.get('region')||'US-WA']||{ready:false};
 if(path==='/api/workspace/industries')return data.industryScopes;
 if(path==='/api/workspace/map'){
  const region=p.get('region'),records=region?(data.maps[region||"US-WA"]?.markers||[]):Object.values(data.maps).flatMap(d=>d.markers||[]),seen=new Set();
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
function publicIssueBrief(issue){
 const facts=issue.facts.filter(f=>f.sources?.length).map(f=>f.text);
 const impacts=(issue.documented_historical_impacts||[]).filter(f=>f.sources?.length).map(f=>f.text);
 const checks=(issue.actions||[]).filter(f=>f.sources?.length).map(f=>f.text);
 const sections=[['핵심 요약',facts],['과거 영향',impacts],['확인할 사항',checks],['적용 범위',[issue.scope_note]]];
 return sections.filter(([,rows])=>rows.length).map(([label,rows])=>[label,...rows].join('\n')).join('\n\n');
}
async function publicMutate(url,body,method='POST'){
 const data=await publicBundle,c=data.catalog,path=new URL(url,location.origin).pathname,store=publicNotebook(),parts=path.split('/').filter(Boolean),kind=parts[3],id=parts[4];
 if(kind==='analyze'){
  const selected=store.items.filter(i=>!i.deleted&&(body.item_ids||[]).includes(i.id));if(!selected.length||selected.length>50)throw Error('근거를 1~50개 선택하세요.');const terms=String(body.question||'').split(/\s+/).filter(t=>t.length>=2),scores=selected.map(i=>terms.filter(t=>(i.title+' '+(i.snapshot.product_labels||[]).join(' ')).includes(t)).length),best=Math.max(...scores);const rows=best?selected.filter((i,n)=>scores[n]>0):selected;
  return {scope:'선택한 브라우저 저장 근거의 요약입니다. 새로운 거래·위험 판단을 생성하지 않습니다.',engine:'local_evidence',question:body.question,sections:rows.map(i=>({title:i.title,note:i.note,facts:i.kind==='sc_issue'?i.snapshot.facts.map(f=>({text:f.text,citations:f.sources})):[{text:i.snapshot.role||i.snapshot.profile?.overview||i.title,citations:JSON.parse(i.source_urls_json).map(url=>({url,title:i.title}))}]}))};
 }
 if(kind==='items'&&method==='POST'){
  const previous=store.items.find(i=>i.kind===body.kind&&i.entity_id===body.entity_id);if(previous){previous.deleted=0;publicStore(store);return {id:previous.id,existing:true};}
  let snapshot,title;
  if(body.kind==='ai'&&body.analysis?.sections?.length){
   const sections=body.analysis.sections;
   const warning=body.analysis.language==='en'?'AI inference · Verify sources':'AI 추론 · 원문 확인 필요';
   snapshot={issue_ids:body.analysis.issue_ids,model:body.analysis.model,sources:sections.flatMap(s=>s.sources),
    summary:[warning,...sections.map(s=>s.heading+' · '+s.text+' '+s.sources[0].url)].join('\n')};
   title='Gemini · '+sections[0].text.slice(0,90);
  }
  else if(body.kind==='sc_company'){snapshot=publicCompany(c,body.entity_id);title=snapshot.name;}
  else if(body.kind==='sc_relationship'){snapshot=c.relationships.find(e=>e.id===body.entity_id);if(!snapshot)throw Error('관계를 찾지 못했습니다.');title=scName(c,snapshot.from)+' · '+scName(c,snapshot.to);}
  else if(body.kind==='sc_issue'){snapshot=data.investigation.issues.find(i=>i.id===body.entity_id);title=snapshot?.title;}
  else if(body.kind==='sc_product'){snapshot=data.products[body.entity_id];if(!snapshot)throw Error('품목을 찾지 못했습니다.');title=snapshot.product_name;}
  else if(body.kind==='sc_network'||body.kind==='sc_ecosystem'){
   const fields=body.entity_id.split('|'),ecosystem=body.kind==='sc_ecosystem',p=new URLSearchParams(ecosystem?{industry:fields[0]==='all'?'':fields[0],relation:fields[1],as_of:fields[2]}:{company:fields[0],hops:fields[1],direction:fields[2],relation:fields[3],as_of:fields[4]});
   snapshot=publicGraph(c,p,ecosystem);if(fields[ecosystem?3:5]==='hide_plans')snapshot.edges=snapshot.edges.filter(e=>!['planned','announced'].includes(e.realization));snapshot.relationships=snapshot.edges;title=ecosystem?'산업별 공급망':scName(c,snapshot.root)+' 공급망';
  }else if(body.kind==='event'){snapshot=data.events[body.entity_id];title=snapshot?.title;}
  else if(body.kind==='official_event'){snapshot=data.news.rows.find(e=>e.id===body.entity_id);title=snapshot?.title;}
  else if(body.kind==='facility'){snapshot=data.facilities[body.entity_id];title=snapshot?.name;}
  else throw Error('이 자료는 기업·제품·관계 상세에서 저장할 수 있습니다.');
  if(!snapshot||!title)throw Error('저장할 자료가 없습니다.');
  const sources=[...(snapshot.articles||[]),...(snapshot.source_links||[]),...(snapshot.sources||[]),...(snapshot.evidence||[]),...(snapshot.relationships||[]).flatMap(e=>e.evidence||[])],urls=[...new Set(sources.map(s=>s.url).filter(u=>safeUrl(u)))];if(snapshot.source_url&&safeUrl(snapshot.source_url))urls.push(snapshot.source_url);if(snapshot.trade?.ready&&safeUrl(snapshot.trade.source_url))urls.push(snapshot.trade.source_url);
  const item={id:publicId(),kind:body.kind,entity_id:body.entity_id,title,snapshot:structuredClone(snapshot),snapshot_json:JSON.stringify(snapshot),source_urls_json:JSON.stringify(urls),note:'',tags:'',version:1,deleted:0};store.items.push(item);publicStore(store);return {id:item.id,existing:false};
 }
 if(kind==='items'&&method==='PATCH'){
  const item=store.items.find(i=>i.id===id);if(!item||body.version!==item.version)throw Error('저장 자료가 변경되었습니다. 목록을 다시 여세요.');
  for(const key of ['note','tags','deleted'])if(body[key]!==undefined)item[key]=body[key];item.version++;publicStore(store);return {id,version:item.version};
 }
 if(kind==='reports'&&method==='POST'){
  const items=store.items.filter(i=>!i.deleted&&(body.item_ids||[]).includes(i.id));if(!items.length||items.length>50)throw Error('자료를 1~50개 선택하세요.');
  const doc={title:body.title,report_type:body.report_type,sections:items.map(i=>({heading:i.title,text:[i.kind==='sc_issue'?publicIssueBrief(i.snapshot):researchDetail(i)||i.title,i.note].filter(Boolean).join('\n\n')})),citations:items.flatMap(i=>JSON.parse(i.source_urls_json).map(url=>({url,title:i.title}))),tables:items.map(i=>({heading:i.title,columns:['공급 기업','상대 기업','관계','제품'],rows:(i.kind==='sc_relationship'?[i.snapshot]:i.snapshot.relationships||[]).map(e=>[scName(c,e.from),scName(c,e.to),e.type_name,e.product||''])})).filter(t=>t.rows.length),charts:[],limitations:['공식 공개자료와 이 브라우저에 저장한 메모를 기준으로 작성했습니다.','기업 관계가 같은 제품·물량의 연속 이동이나 현재 공급 완료를 뜻하지 않습니다.']};
  for(const item of items){if(item.kind==='sc_issue')doc.tables.push({heading:item.title+' 시간 흐름',columns:['날짜','구분','공식 기록'],rows:item.snapshot.timeline.map(t=>[t.date,t.kind,t.title])});const points=(item.snapshot.facilities||[]).filter(f=>f.coordinates).map(f=>({name:f.facility_name,...f.coordinates}));if(points.length)doc.charts.push({kind:'map',heading:item.title+' 시설 위치 (저장 위·경도)',points,labels:points.map(p=>p.name),values:points.map(()=>null)});const trade=item.snapshot.trade;if(trade?.ready)doc.charts.push({kind:'flow',heading:item.title+' · '+trade.period+' 미국 수출 상위 6개 상대국 (USD)',labels:trade.rows.slice(0,6).map(r=>r.country),values:trade.rows.slice(0,6).map(r=>r.value)});const edges=item.kind==='sc_relationship'?[item.snapshot]:item.snapshot.relationships||[];if(edges.length){const ids=[...new Set(edges.flatMap(e=>[e.from,e.to]))].slice(0,12);doc.charts.push({kind:'network',heading:item.title+' 기업 관계도'+(new Set(edges.flatMap(e=>[e.from,e.to])).size>12?' · 주요 12개 기업, 전체는 표 참조':''),node_ids:ids,labels:ids.map(id=>scName(c,id)),edges:edges.filter(e=>ids.includes(e.from)&&ids.includes(e.to))});}}
  doc.source_snapshots=items.map(({snapshot:s})=>({id:s.id,product_id:s.product_id,facts:!!s.facts,issue_ids:s.issue_ids,model:s.model}));
  const report={id:publicId(),title:body.title,report_type:body.report_type,version:1,document:doc};store.reports.push(report);publicStore(store);return {id:report.id,version:1};
 }
 if(kind==='reports'&&method==='PATCH'){
  const report=store.reports.find(r=>r.id===id);if(!report||report.version!==body.version)throw Error('보고서가 변경되었습니다. 다시 여세요.');
  if(typeof body.title!=='string'||!body.title.trim()||body.title.length>200||!Array.isArray(body.sections)||!body.sections.length||body.sections.length>100||body.sections.some(s=>typeof s.heading!=='string'||typeof s.text!=='string'||s.heading.length>200||s.text.length>100000))throw Error('제목과 본문 섹션을 확인하세요.');report.title=body.title;report.document.title=body.title;report.document.sections=body.sections;if(body.chart_indices)(report.document.charts||[]).forEach((c,i)=>c.hidden=!body.chart_indices.includes(i));report.version++;publicStore(store);return {id,version:report.version};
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
 const data=await publicBundle;
 if(token!==generation)return;
 const catalog=data.catalog;
 const sites=new Map();
 for(const facility of catalog.facilities){
  for(const id of [facility.operator_company_id,facility.owner_company_id,facility.related_company_id]){
   if(!id)continue;
   if(!sites.has(id))sites.set(id,new Set());
   if(facility.region_id)sites.get(id).add(facility.region_id);
  }
 }
 const companies=catalog.entities.filter(company=>sites.has(company.id));
 const region=query().get('region')||'';
 const countries=[...new Set(companies.map(company=>company.country).filter(Boolean))].sort();
 const options=rows=>rows.map(([id,name])=>`<option value="${esc(id)}">${esc(name)}</option>`).join('');
 title('시설과 사업장','공식 등록 좌표와 기업이 공개한 사업장 자료를 살펴보세요.');
 $('view').innerHTML=`<section class="panel"><div id="public-facility-map" style="height:390px"></div></section>
  <section class="section-gap"><h2>기업별 사업장 원문</h2>
  <form id="site-filters">
   <label>기업 검색<input type="search" name="q" placeholder="기업명 검색"></label>
   <label>기업 국가<select name="country"><option value="">전체 국가</option>${options(countries.map(id=>[id,id]))}</select></label>
   <label>산업 분야<select name="industry"><option value="">전체 산업</option>${options(catalog.industries.map(i=>[i.industry_id,i.industry_name]))}</select></label>
   <label>사업장 소재 주<select name="state"><option value="">전체 주</option>${options(Object.entries({...regions,'US-CA':'California'}).filter(([id])=>id!=='US-CA-NORTH'))}</select></label>
   <button type="reset">초기화</button>
  </form><div class="sc-company-grid" id="site-cards" aria-live="polite"></div></section>`;
 const form=$('site-filters');
 form.elements.q.value=query().get('q')||'';
 function update(){
  const filters=Object.fromEntries(new FormData(form));
  const term=filters.q.trim().toLowerCase();
  const rows=companies.filter(company=>{
   if(filters.country&&company.country!==filters.country)return false;
   if(filters.industry&&!company.industries.includes(filters.industry))return false;
   if(filters.state&&![...sites.get(company.id)].some(id=>id===filters.state||
     (filters.state==='US-CA'&&['US-CA-NORTH','US-CA-BAY9'].includes(id))))return false;
   return [company.name,company.name_en,company.aliases,company.official_url].join(' ').toLowerCase().includes(term);
  });
  $('site-cards').innerHTML=rows.map(scCompanyCard).join('')||empty('필터와 일치하는 기업이 없습니다.');
  scBindCompanies($('site-cards'));
 }
 form.oninput=update;
 form.onsubmit=e=>{e.preventDefault();update();};
 form.onreset=()=>queueMicrotask(update);
 update();
 if(window.L){const map=workspaceMap=L.map('public-facility-map').setView(region==='US-AK'?[63,-153]:[44,-120],5);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap contributors'}).addTo(map);const boundary=data.boundaries[region];if(boundary?.ready){const layer=L.geoJSON(boundary).addTo(map);map.fitBounds(layer.getBounds());}
 for(const r of data.maps[region||"US-WA"]?.markers||[]){const url=r.registry_id?'https://frs-public.epa.gov/ords/frs_public2/fii_query_detail.disp_program_facility?p_registry_id='+encodeURIComponent(r.registry_id):null;L.circleMarker([r.latitude,r.longitude],{radius:r.count>1?7:5,color:'#367f9f',fillOpacity:.6}).bindPopup(`<strong>${esc(r.name||'시설 묶음')}</strong>${url?'<p>'+source(url,'EPA 시설 원문')+'</p>':''}`).addTo(map);}}
}
function publicReportHtml(doc){return ivReportHtml(doc);}

function publicDownload(blob,name){const a=document.createElement('a'),url=URL.createObjectURL(blob);a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);}
async function publicExport(id,format){
 const report=publicNotebook().reports.find(r=>r.id===id);if(!report)throw Error('보고서를 찾지 못했습니다.');
 if(format==='docx'){publicDownload(await publicDocx(ivReportLanguage(report.document)),'kotra_report.docx');return;}
 const html=publicReportHtml(report.document);
 if(format==='pdf'){
  const area=document.createElement('section');area.id='public-print';area.innerHTML=html;document.body.append(area);window.print();area.remove();return;
 }
 publicDownload(new Blob([html],{type:'text/html;charset=utf-8'}),'kotra_report.html');
}
async function publicDocx(doc){
 const xmlEscape=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
 const paragraph=t=>'<w:p><w:r><w:t xml:space="preserve">'+xmlEscape(t)+'</w:t></w:r></w:p>';
 let body=paragraph(doc.title)+doc.sections.map(s=>paragraph(s.heading)+paragraph(s.text)).join('')+(doc.tables||[]).map(t=>paragraph(t.heading)+t.rows.map(r=>paragraph(r.join(' · '))).join('')).join('')+doc.citations.map(c=>paragraph(c.title+' '+c.url)).join('')+doc.limitations.map(paragraph).join('');
 const files={'[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>','_rels/.rels':'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>','word/document.xml':'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body></w:document>'};
 const imageRels=[];
 for(const [index,chart]of (doc.charts||[]).filter(c=>!c.hidden).entries()){
  const svg=ivReportChart(chart),blob=new Blob([svg],{type:'image/svg+xml'}),url=URL.createObjectURL(blob);let png;
  try{const img=new Image();await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error('보고서 시각화 변환 실패'));img.src=url;});const canvas=document.createElement('canvas');canvas.width=1200;canvas.height=Math.round(img.height/img.width*1200)||600;canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);const result=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));if(!result)throw Error('차트 이미지 생성 실패');png=new Uint8Array(await result.arrayBuffer());}finally{URL.revokeObjectURL(url);}
  const id='chart'+index;files['word/media/'+id+'.png']=png;imageRels.push('<Relationship Id="'+id+'" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/'+id+'.png"/>');
  const drawing='<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><wp:extent cx="5486400" cy="2743200"/><wp:docPr id="'+(index+1)+'" name="'+id+'"/><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="0" name="'+id+'"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="'+id+'"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="5486400" cy="2743200"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>';
  files['word/document.xml']=files['word/document.xml'].replace('<w:sectPr>',paragraph(chart.heading)+drawing+'<w:sectPr>');
 }
 files['word/_rels/document.xml.rels']='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+imageRels.join('')+'</Relationships>';
 files['[Content_Types].xml']=files['[Content_Types].xml'].replace('<Default Extension="rels"','<Default Extension="png" ContentType="image/png"/><Default Extension="rels"');
 return new Blob([publicZip(files)],{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
}
function publicZip(files){
 const encoder=new TextEncoder(),local=[],central=[];let offset=0;
 const header=n=>{const data=new Uint8Array(n);return [data,new DataView(data.buffer)];};
 const crc32=bytes=>{let c=0xffffffff;for(const b of bytes){c^=b;for(let i=0;i<8;i++)c=c&1?0xedb88320^(c>>>1):c>>>1;}return (c^0xffffffff)>>>0;};
 for(const [path,text]of Object.entries(files)){
  const name=encoder.encode(path),bytes=text instanceof Uint8Array?text:encoder.encode(text),crc=crc32(bytes),[a,v]=header(30+name.length);v.setUint32(0,0x04034b50,true);v.setUint16(4,20,true);v.setUint16(6,0x800,true);v.setUint32(14,crc,true);v.setUint32(18,bytes.length,true);v.setUint32(22,bytes.length,true);v.setUint16(26,name.length,true);a.set(name,30);local.push(a,bytes);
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
 const oldResearch=renderResearch;renderResearch=async token=>{await oldResearch(token);if(token===generation){const p=document.createElement('p');p.className='iv-caption';p.textContent='자료와 보고서는 이 브라우저에만 저장됩니다.';$('view').querySelector('.iv-flow-title')?.append(p);}};
 const fixLinks=()=>{document.querySelectorAll('a[href^="/"]').forEach(a=>{const value=a.getAttribute('href');if(/^\/(dashboard|discovery|supply-chain|research|companies|facilities|events|issues|map|industries|regions)(\/|\?|$)/.test(value))a.href=publicHref(value);});document.querySelectorAll('a[href*="/export?format=pdf"]').forEach(a=>{if(a.textContent!=='PDF 인쇄·저장')a.textContent='PDF 인쇄·저장';a.removeAttribute('download');});};
 new MutationObserver(fixLinks).observe(document.body,{childList:true,subtree:true});fixLinks();
 document.addEventListener('click',e=>{const a=e.target.closest('a');if(!a)return;const fragment=a.getAttribute('href');if(fragment?.startsWith('#')&&!fragment.startsWith('#/')){const target=document.getElementById(fragment.slice(1));if(target){e.preventDefault();e.stopImmediatePropagation();target.scrollIntoView({behavior:'smooth'});}return;}const u=new URL(a.href,location.href);if(u.pathname.includes('/api/workspace/research/reports/')&&u.pathname.endsWith('/export')){e.preventDefault();e.stopImmediatePropagation();publicExport(u.pathname.split('/').slice(-2)[0],u.searchParams.get('format')).catch(err=>notice(err.message,true));}},true);
 window.addEventListener('hashchange',()=>{if(renderedLocation!==publicPath()+publicSearch())render();});render();
}
