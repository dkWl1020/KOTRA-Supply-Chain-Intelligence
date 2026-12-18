'use strict';
async function renderInvestigationCalendar(token){
 const d=await ivData();if(token!==generation)return;const p=query(),month=p.get('month')||d.as_of.slice(0,7);if(!/^\d{4}-(0[1-9]|1[0-2])$/.test(month))throw Error('달력 월 형식 오류');
 const all=ivCalendarRows(d.issues,d.as_of,d.calendar?.rows);
 const watch=new Set(ivStorage('kotra-sc-dates',[]));
 const issueOf=r=>d.issues.find(i=>i.id===r.issue_id);
 const level=r=>{const i=issueOf(r);return i&&ivIssueRisk(i)||'unknown';};
 const riskNames={unknown:'미평가',normal:'정상',watch:'관심',caution:'주의',alert:'경보'};
 const place=r=>r.region_ids?.length?r.region_ids:['unknown'];
 const rows=all.filter(r=>(p.get('scope')!=='interests'||watch.has(r.id))&&(!p.get('region')||place(r).includes(p.get('region')))&&(!p.get('risk')||level(r)===p.get('risk'))&&(!p.get('type')||r.kind===p.get('type')));
 const selected=rows.filter(r=>r.date.startsWith(month)),date=new Date(month+'-01T00:00:00Z'),first=new Date(date);
 first.setUTCDate(1-first.getUTCDay());
 const url=changes=>{const next=new URLSearchParams(p);for(const [k,v] of Object.entries(changes))if(v)next.set(k,v);else next.delete(k);return '/events?'+next;};
 const shift=n=>{const target=new Date(date);target.setUTCMonth(target.getUTCMonth()+n);return url({month:target.toISOString().slice(0,7),event:null});};
 const options=(key,values)=>Object.entries(values).map(([id,name])=>`<option value="${esc(id)}" ${p.get(key)===id?'selected':''}>${esc(name)}</option>`).join('');
 const list=p.get('layout')==='list';
 const entry=r=>`<button type="button" data-date-id="${esc(r.id)}" class="iv-date-entry ${r.days<0?'past':'future'}">${watch.has(r.id)?'★ ':''}${list?esc(r.date)+' · ':''}${esc(r.title)}</button>`;
 const monthGrid=`<div class="iv-calendar-scroll"><div class="iv-month">${['일','월','화','수','목','금','토'].map(v=>`<div class="iv-weekday">${v}</div>`).join('')}${Array.from({length:42},(_,i)=>{
  const when=new Date(first);when.setUTCDate(first.getUTCDate()+i);const day=when.toISOString().slice(0,10);
  return `<div class="${day.startsWith(month)?'':'iv-outside'} ${day===d.as_of?'iv-today':''}"><time datetime="${day}">${when.getUTCDate()}</time>${selected.filter(r=>r.date===day).map(entry).join('')}</div>`;
 }).join('')}</div></div>`;
 const next=rows.find(r=>r.days>=0);
 const months=[...new Set(rows.map(r=>r.date.slice(0,7)))].sort();
 const empty=`<p class="iv-caption">이 달에 조건과 일치하는 일정이 없습니다.</p>`;
 title('리스크 캘린더','공식 발표와 시행 예정일을 확인하세요. 기준일 '+d.as_of);
 $('view').innerHTML=`<div class="iv-cal-controls">
 <select id="iv-calendar-scope" aria-label="일정 범위">${options('scope',{all:'전체 일정',interests:'★ 관심 일정'})}</select>
 <select id="iv-cal-region" aria-label="지역">${options('region',{'':'전체 지역',...regions,unknown:'지역 미지정'})}</select>
 <select id="iv-cal-risk" aria-label="관련 이슈 위험도">${options('risk',{'':'관련 이슈 위험도',...riskNames})}</select>
 <select id="iv-cal-type" aria-label="유형">${options('type',{'':'전체 유형',...Object.fromEntries(all.map(r=>[r.kind,r.kind]))})}</select>
 <button id="iv-layout">${list?'월간 보기':'목록 보기'}</button>
 <button id="iv-ics" class="primary" ${rows.length?'':'disabled'}>필터 일정 ICS · Google / Outlook</button></div>
 <div class="iv-cal-layout"><section class="iv-paper">
 <div class="iv-calendar-toolbar"><div class="actions">${link(shift(-1),'← 이전','button')}<input type="month" id="iv-calendar-month" value="${month}" aria-label="조회 월">${link(shift(1),'다음 →','button')}</div>
 <button id="iv-next-date" ${next?'':'disabled'}>다음 예정 일정</button></div>
 ${months.length?`<nav class="iv-month-links" aria-label="일정 있는 달"><strong>${ivHomeEn()?'Months with events':'일정 있는 달'}</strong>${months.map(m=>`<a href="${esc(url({month:m,event:''}))}" aria-current="${m===month?'page':'false'}">${m} · ${rows.filter(r=>r.date.startsWith(m)).length}</a>`).join('')}</nav>`:''}
 ${list?`<div class="iv-agenda">${selected.map(entry).join('')||empty}</div>`:monthGrid}</section>
 <aside><section class="iv-paper" id="iv-event-info" aria-live="polite"></section>
 <section class="iv-paper section-gap"><h3>이번 달 요약 · ${selected.length}건</h3>
 ${[...new Set(selected.map(r=>r.kind))].map(k=>`<p>${esc(k)} · ${selected.filter(r=>r.kind===k).length}건</p>`).join('')||empty}
 <small>ICS 파일은 선택한 필터의 전체 기간 일정 ${rows.length}건을 포함합니다.</small></section></aside></div><section class="iv-note-block"><label for="iv-calendar-note">${esc(month)} 개인 조사 메모</label><textarea class="iv-calendar-note" id="iv-calendar-note" maxlength="10000" placeholder="회의·후속 조사 내용을 기록하세요.">${esc(ivStorage('kotra-calendar-notes',{})[month]||'')}</textarea><button id="iv-note-save">메모 저장</button><p class="iv-caption">메모는 이 브라우저에 저장되며 공식 일정이나 다른 방문자에게 공개되지 않습니다.</p></section>`;
 ivFlowHeader(token);
 ivReviewCalendar(d,month,token);
 const download=events=>{
  const file=URL.createObjectURL(new Blob([ivIcs(events)],{type:'text/calendar;charset=utf-8'}));
  const a=document.createElement('a');a.href=file;a.download='kotra-official-calendar.ics';a.click();setTimeout(()=>URL.revokeObjectURL(file),1500);
 };
 function show(r){
  const box=$('iv-event-info');
  if(!r){box.innerHTML=empty+(next?link(url({month:next.date.slice(0,7),event:next.id}),'다음 일정 · '+next.date+' →'):link('/events?view=calendar','필터 초기화'));return;}
  document.querySelectorAll('[data-date-id]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.dateId===r.id)));
  box.innerHTML=`<p class="eyebrow">${esc(r.date)} · ${r.days<0?'지난 일정':r.days===0?'D-Day':'D−'+r.days}</p>
   <h3>${esc(r.title)}</h3><p>${esc(r.scope_note||r.kind)}</p><p>지역 · ${esc(place(r).map(k=>regions[k]||'미지정').join(', '))}</p>
   <p>관련 이슈 위험도 · ${esc(riskNames[level(r)]||'미평가')}</p><p>${ivCites(r.sources)}</p>
   ${r.issue_id?link(ivUrl(r.issue_id),'이슈 상세 보기 →','button'):''}
   <button id="iv-date-star">${watch.has(r.id)?'★ 관심 일정 해제':'☆ 관심 일정 추가'}</button> <button id="iv-date-file">일정 1건 ICS</button>`;
  if(ivHomeEn())ivTranslateControls(box,true);
  $('iv-date-file').onclick=()=>download([r]);
  $('iv-date-star').onclick=()=>{
   if(watch.has(r.id))watch.delete(r.id);else watch.add(r.id);
   if(ivStore('kotra-sc-dates',[...watch])){
    if(p.get('scope')==='interests'){navigate(url({event:null}),true);return;}
    document.querySelectorAll('[data-date-id]').forEach(b=>{if(b.dataset.dateId===r.id)b.textContent=(watch.has(r.id)?'★ ':'')+b.textContent.replace(/^★ /,'');});
    show(r);
   }
  };
 }
 document.querySelectorAll('[data-date-id]').forEach(b=>b.onclick=()=>{
  const r=selected.find(item=>item.id===b.dataset.dateId);
  if(!r)return;
  show(r);
  const selectedUrl=url({event:r.id});
  history.replaceState(history.state,'',typeof publicHref==='function'?publicHref(selectedUrl):selectedUrl);
  renderedLocation=publicPath()+publicSearch();
  if(innerWidth<900)$('iv-event-info').scrollIntoView({block:'start'});
 });
 show(selected.find(r=>r.id===p.get('event'))||selected[0]);
 for(const [id,key]of Object.entries({'iv-calendar-scope':'scope','iv-calendar-month':'month','iv-cal-region':'region','iv-cal-risk':'risk','iv-cal-type':'type'}))$(id).onchange=e=>navigate(url({[key]:e.target.value,event:null}));
 $('iv-layout').onclick=()=>navigate(url({layout:list?null:'list'}));
 $('iv-next-date').onclick=()=>{if(next)navigate(url({month:next.date.slice(0,7),event:next.id}));};
 $('iv-ics').onclick=()=>download(rows);
 $('iv-note-save').onclick=()=>{const notes=ivStorage('kotra-calendar-notes',{});notes[month]=$('iv-calendar-note').value;ivStore('kotra-calendar-notes',notes);notice('이 브라우저에 메모를 저장했습니다.');};

}
let ivPromise=null,ivContext={};
const ivData=()=>ivPromise||(ivPromise=Promise.all([scCatalog(),get('/api/supply-chain/investigation'),get('/api/supply-chain/calendar')]).then(([catalog,d,calendar])=>({...d,catalog,calendar})).catch(e=>{ivPromise=null;throw e;}));
const ivUrl=(id,params={})=>'/issues/'+encodeURIComponent(id)+(Object.keys(params).length?'?'+new URLSearchParams(params):'');
const ivProduct=(id,params={})=>'/discovery?'+new URLSearchParams({product:id,...params});
const ivName=(c,id)=>c.entities.find(n=>n.id===id)?.name||id;
const ivProductName=(c,id)=>c.products.find(n=>n.product_id===id)?.product_name||id;
const ivStorage=(key,fallback)=>{try{return JSON.parse(localStorage.getItem(key))??fallback;}catch{return fallback;}};
function ivIssueGraph(c,issue){
 const paths=ivPaths(c,issue),ids=new Set(paths.map(p=>p.company_id)),edges=[...new Map(paths.flatMap(p=>p.edges).map(e=>[e.id,e])).values()],nodes=c.entities.filter(n=>ids.has(n.id));if(!edges.length)return '';
 const g={nodes,edges,root:issue.company_ids[0],layout:'network'},layout=scNetworkLayout(g);
 return `<div class="iv-context-network"><svg viewBox="0 0 ${layout.width} ${layout.height}" role="group" aria-label="이슈 관련 기업의 공식 관계. 기업을 선택하면 상세가 열립니다."><defs><marker id="iv-context-arrow" markerWidth="8" markerHeight="8" refX="8" refY="4" orient="auto"><path d="M0 0L8 4L0 8" fill="#7a9fae"/></marker></defs>${edges.map(e=>`<path d="${scCurve(layout.positions[e.from],layout.positions[e.to])}" fill="none" stroke="#9ab7bf" stroke-width="2" marker-end="url(#iv-context-arrow)"><title>${esc(e.product||e.type_name)}</title></path>`).join('')}${nodes.map(n=>{const p=layout.positions[n.id],direct=issue.company_ids.includes(n.id);return `<g data-company="${esc(n.id)}" role="button" tabindex="0" aria-label="${esc(n.name)} 상세" style="cursor:pointer"><circle cx="${p.x}" cy="${p.y}" r="${direct?28:20}" fill="${scVisual(n).color}" opacity="${direct?1:.8}"/><text x="${p.x}" y="${p.y+44}" text-anchor="middle" font-size="14" fill="#24465c" style="paint-order:stroke;stroke:#fff;stroke-width:4px">${esc(n.name)}</text></g>`;}).join('')}</svg><p class="iv-caption">진한 중심: 이슈 원문의 기업 · 주변: 공식 관계를 따라 연결된 조사 대상. 화살표는 관계 방향입니다.</p></div>`;
}
function ivStore(key,value){try{localStorage.setItem(key,JSON.stringify(value));return true;}catch{notice('브라우저 저장 공간을 확인하세요.',true);}}
function ivBadge(issue){const risk=ivIssueRisk(issue),labels={normal:'정상',watch:'관심',caution:'주의',alert:'경보'};return `<span class="iv-status iv-${esc(risk||issue.status)}">${esc(risk?labels[risk]:IV_STATUS[issue.status])}</span>`;}
function ivRiskBrief(issue, target){
 if(!issue)return '';
 const en=ivHomeEn();
 const impacts=(issue.documented_historical_impacts||[]).filter(row=>!target||row.target_id===target);
 const steps=[
  [en?'Reported event':'발생 경위',issue.facts?.[0]],
  [en?'Documented past impact':'확인된 과거 영향',impacts[0]],
  [en?'Suggested check':'확인할 사항',issue.actions?.[0]]
 ];
 const rows=steps.map(([label,row])=>{
  const cites=ivCites(row?.sources);
  const message=row?.text&&cites?row.text:(en?'Further evidence needed':'추가 근거 필요');
  return '<div><dt>'+esc(label)+'</dt><dd>'+esc(message)+'</dd>'+ (cites?'<dd>'+cites+'</dd>':'')+'</div>';
 });
 return '<section class="iv-risk-brief"><h3>'+esc(issue.title)+'</h3><dl>'+rows.join('')+'</dl></section>';
}
function ivCites(items){return (items||[]).map((s,i)=>source(s.url,s.publisher||s.title||'원문 '+(i+1))).join(' · ');}
function ivIssueCard(issue,c,context={}){return `<article class="iv-issue-row"><div class="iv-issue-date"><span>${esc(IV_KINDS[issue.kind]||'이슈')}</span><time>${esc(issue.timeline.at(-1)?.date||'')}</time></div><div>${ivBadge(issue)}<h3>${link(ivUrl(issue.id,context),issue.title)}</h3><p>${esc(issue.summary)}</p><div class="iv-chips">${(issue.product_ids||[]).slice(0,3).map(id=>link(ivProduct(id),ivProductName(c,id))).join('')}</div></div><a class="iv-open" href="${ivUrl(issue.id,context)}" aria-label="${esc(issue.title)} 상세">↗</a></article>`;}
function ivFilters(c,p,{home=false}={}){
 return `<form id="iv-filters" class="iv-filterbar"><div class="field ${home?'':'grow'}"><label for="iv-region">관심 지역</label><select id="iv-region" name="region"><option value="">전체 지역</option>${Object.entries(regions).map(([id,name])=>`<option value="${id}" ${p.get('region')===id?'selected':''}>${name}</option>`).join('')}</select></div><div class="field"><label for="iv-product">관심 품목</label><select id="iv-product" name="product"><option value="">전체 품목</option>${c.products.map(item=>`<option value="${item.product_id}" ${p.get('product')===item.product_id?'selected':''}>${esc(item.product_name)}</option>`).join('')}</select></div>${home?'':`<div class="field"><label for="iv-industry">산업</label><select id="iv-industry" name="industry"><option value="">전체 산업</option>${c.industries.map(i=>`<option value="${i.industry_id}" ${p.get('industry')===i.industry_id?'selected':''}>${esc(i.industry_name)}</option>`).join('')}</select></div><div class="field"><label for="iv-state">이슈 상태</label><select id="iv-state" name="status"><option value="">전체 상태</option>${Object.entries(IV_STATUS).map(([id,name])=>`<option value="${id}" ${p.get('status')===id?'selected':''}>${name}</option>`).join('')}</select></div><div class="field"><label for="iv-kind">이슈 유형</label><select id="iv-kind" name="kind"><option value="">전체 유형</option>${Object.entries(IV_KINDS).map(([id,name])=>`<option value="${id}" ${p.get('kind')===id?'selected':''}>${name}</option>`).join('')}</select></div><div class="field"><label for="iv-risk">위험 평가</label><select id="iv-risk" name="risk"><option value="">전체 평가</option>${Object.entries({unknown:'미평가',normal:'정상',watch:'관심',caution:'주의',alert:'경보'}).map(([id,name])=>`<option value="${id}" ${p.get('risk')===id?'selected':''}>${name}</option>`).join('')}</select></div>`}<button class="primary">적용</button>${home?link('/events?view=calendar','일정 보기','button'):link('/discovery','초기화','button')}</form>`;
}
function ivBindFilters(path){$('iv-filters').onsubmit=e=>{e.preventDefault();const params=new URLSearchParams(new FormData(e.target));for(const [k,v]of query())if(!params.has(k)&&!['product','industry','region','status','kind','risk'].includes(k))params.set(k,v);for(const [k,v]of [...params])if(!v&&!(path==='/dashboard'&&k==='region'))params.delete(k);navigate(path+'?'+params);};}
function ivRibbon(c,region){return `${c.products.filter(item=>scInterests().includes(item.product_id)).map(item=>`<a href="${ivProduct(item.product_id,{region})}"><span>${scIcon('chip',30)}</span><div><h3>${esc(item.product_name)}</h3><p>정책·공급 기업·국가 흐름을 함께 조사</p></div><b>↗</b></a>`).join('')}`;}
function ivProductStrip(c){
 const pins=new Set(scInterests());
 return `<div class="iv-section-head"><h2>${ivHomeEn()?"Pinned products":"관심 품목"}</h2><button type="button" id="iv-edit-pins">${ivHomeEn()?"+ Select":"＋ 품목 선택"}</button></div>
 <div class="iv-interest-strip">${c.products.filter(p=>pins.has(p.product_id)).map(p=>link(ivProduct(p.product_id),p.product_name)).join('')||'자주 보는 품목을 선택하세요.'}</div>`;
}
function ivEditPins(c,region){
 const en=ivHomeEn();
 const dialog=document.createElement('dialog'),pins=new Set(scInterests());
 dialog.className='iv-picker';
 dialog.setAttribute('aria-labelledby','iv-picker-heading');
 dialog.innerHTML=`<form method="dialog">
  <div class="iv-section-head"><h2 id="iv-picker-heading">${en?'Select pinned products':'관심 품목 선택'}</h2><button value="cancel" aria-label="${en?'Close':'닫기'}">✕</button></div>
  <input type="search" aria-label="${en?'Find products':'품목 찾기'}" placeholder="${en?'Search by product name':'품목명으로 찾기'}" autofocus>
  <div class="iv-options">${c.products.map(p=>`<label><input type="checkbox" value="${esc(p.product_id)}" ${pins.has(p.product_id)?'checked':''}>${esc(p.product_name)}</label>`).join('')}</div>
  <p role="status"></p><footer><button value="cancel">${en?'Cancel':'취소'}</button><button type="button" class="primary">${en?'Save selection':'선택 저장'}</button></footer>
 </form>`;
 $('view').append(dialog);
 const options=[...dialog.querySelectorAll('label')],search=dialog.querySelector('[type=search]'),status=dialog.querySelector('p');
 function refresh(){
  const term=search.value.trim().toLowerCase();
  for(const row of options)row.hidden=!row.textContent.toLowerCase().includes(term);
  status.textContent=(options.every(row=>row.hidden)?(en?'No matches · ':'검색 결과 없음 · '):'')+pins.size+(en?' selected':'개 선택');
 }
 search.oninput=refresh;
 search.onkeydown=e=>{if(e.key==='Enter')e.preventDefault();};
 dialog.onchange=e=>{
  if(e.target.type!=='checkbox')return;
  if(e.target.checked)pins.add(e.target.value);else pins.delete(e.target.value);
  refresh();
 };
 dialog.querySelector('.primary').onclick=()=>{
  try{localStorage.setItem('kotra-sc-interests',JSON.stringify([...pins]));}
  catch{status.textContent='브라우저 저장 공간을 확인하세요.';return;}
  dialog.close('saved');
 };
 dialog.onclose=()=>{
  dialog.remove();
  if(dialog.returnValue==='saved'&&$('iv-edit-pins')){
   $('iv-pinned').innerHTML=ivProductStrip(c);
   $('iv-edit-pins').onclick=()=>ivEditPins(c,region);
   $('iv-edit-pins').focus();
   $('iv-ribbon').innerHTML=ivRibbon(c,region);
  }
 };
 refresh();dialog.showModal();
}
async function ivMap(id,region,issues,c,token){
 if(!window.L||!$(id))return;
 const map=workspaceMap=L.map(id,{scrollWheelZoom:false,zoomAnimation:false,fadeAnimation:false,markerZoomAnimation:false}).setView(region==='US-AK'?[63,-153]:[44,-120],5);
 L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap contributors'}).addTo(map);
 const boundaries=await Promise.all(Object.keys(regions).map(async key=>{try{return {key,data:await get('/api/workspace/boundaries?region='+key)};}catch{return {key,data:{ready:false}};}}));if(token!==generation)return;
 for(const {key,data}of boundaries){if(!data.ready)continue;const direct=issues.filter(i=>i.region_ids?.some(r=>ivRegions(key).includes(r))),selected=key===region;
  const scores={normal:1,watch:2,caution:3,alert:4};
  const level=Math.max(0,...direct.map(i=>scores[ivIssueRisk(i)]||0));
  const label=(ivHomeEn()?['Unrated','Normal','Watch','Caution','Alert']:['미평가','정상','관심','주의','경보'])[level];
  const layer=L.geoJSON(data,{style:{color:selected?'#174ed2':'#617ca9',weight:selected?3:1.5,fillColor:['#cbd5e1','#93aee9','#67bf86','#fac34b','#ed6767'][level],fillOpacity:selected?.65:.44}}).bindTooltip((ivHomeEn()?ivRegionNames:regions)[key]+' · '+label).on('click',()=>{const p=new URLSearchParams(query());p.set('region',key);navigate('/dashboard?'+p);}).addTo(map);
  if(selected)map.fitBounds(layer.getBounds(),{padding:[20,20],animate:false});
 }
}
const ivRegionNames={'US-CA-NORTH':'Northern California','US-WA':'Washington','US-OR':'Oregon','US-ID':'Idaho','US-WY':'Wyoming','US-MT':'Montana','US-AK':'Alaska'};
function ivHomeEn(){return ivStorage('kotra-home-en',false)===true;}
function ivHomeHeader(en){
 const t=(ko,english)=>en?english:ko;
 return `<header class="iv-mast">
  <a class="iv-logo" href="/dashboard">KOTRA</a>
  <nav aria-label="${t('주 메뉴','Main navigation')}">
   <a href="/discovery">${t('기업·산업 탐색','Explore')}</a>
   <a href="/supply-chain">${t('공급망 분석','Supply chain')}</a>
   <a href="/issues">${t('이슈','Issues')}</a>
   <a href="/events?view=calendar">${t('리스크 캘린더','Calendar')}</a>
  </nav>
  <a class="iv-basket" href="/research"><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M5 3h10l4 4v14H5ZM14 3v5h5M8 12h8M8 16h6"/></svg>${t('보고서 자료함','Report workspace')}<b id="iv-saved-count" hidden></b></a>
  <div id="iv-language" role="group" aria-label="Language" translate="no">
   <button type="button" lang="ko" data-lang="ko" aria-label="한국어" aria-pressed="${!en}">KR</button>
   <button type="button" lang="en" data-lang="en" aria-label="English" aria-pressed="${en}">EN</button>
  </div>
  <details><summary>${t('더보기','More')}</summary><div>
   <a href="/map">${t('시설 지도','Facility map')}</a>
   <a href="/research?mode=analysis">${t('저장 근거 분석','Evidence analysis')}</a>
   ${typeof publicRead==='undefined'?`<a href="/industries">${t('산업·지역 비교','Regional comparison')}</a><a href="/index.html">${t('기존 분석 도구','Legacy tools')}</a>
   <a href="/regional_economy.html">${t('경제통계','Economic data')}</a>
   <a href="/admin">${t('자료 관리','Data management')}</a>`:''}
  </div></details>
 </header>`;
}
// Translate interface labels only. Evidence, notes and saved titles keep their original text.
const ivLabels={
 '시설 탐색':'Facility search','등록된 시설의 위치·산업·관련 조직을 확인하세요.':'Review registered sites, industries and organizations.',
 '전체 범위':'Reset map','산업·지역 비교':'Regional comparison','필터 일정 ICS · Google / Outlook':'Export ICS · Google / Outlook',
 '공급망 탐색':'Supply chain','공시·물류 원문 검색':'Search disclosures and logistics','산업 생태계':'Industry network',
 '기업 중심':'By company','중심 기업':'Focus company','공급사':'Suppliers','고객사':'Customers',
 '제품과 서비스가 이어지는 구조에서 공급사·고객사와 연결 원문을 살펴보세요.':'Explore suppliers, customers and their original disclosures.',
 '저장 근거 분석':'Evidence analysis','이슈·정책 조사':'Issues and policies','기업·산업':'Companies and industries',
 '저장 근거':'Saved evidence','선택한 스크랩 안에서 기업 관계와 원문을 함께 검토하세요.':'Review company links and sources from your selection.',
 '← 검색 결과로 돌아가기':'← Back to results','일':'Sun','월':'Mon','화':'Tue','수':'Wed','목':'Thu','금':'Fri','토':'Sat',
 '공급망 리스크 현황':'Supply chain risks','조회 월':'Month','등록 주소':'Registered address',
 '기업·산업 탐색':'Companies and industries','고용 인원':'Employment','사업체 수':'Establishments','연간 급여 (천 USD)':'Annual payroll (USD thousands)',
 '비교하기':'Compare','필터 초기화':'Reset filters','저장 자료 0':'No saved items',
 '원유·석유환산 생산':'Oil and oil-equivalent production','마이크로프로세서':'Microprocessors','바이오의약품':'Biopharmaceuticals',
 'AI 컴퓨팅 플랫폼':'AI computing platforms','상용항공기':'Commercial aircraft','항공기 구조물':'Aircraft structures','클라우드·데이터센터':'Cloud and data centers',
 '중장비 제조·수리':'Heavy equipment manufacturing and repair','초분광 카메라':'Hyperspectral cameras','메탄 탐지 LiDAR':'Methane detection LiDAR',
 '선박 건조·수리':'Shipbuilding and repair','백금족 금속':'Platinum group metals','목재·산림제품':'Timber and forest products','냉동감자':'Frozen potatoes',
 '수산가공품':'Processed seafood','전력':'Electricity','컨테이너 처리':'Container handling','도핑 반도체 웨이퍼':'Doped semiconductor wafers','천연가스':'Natural gas',
 '리서치에 저장':'Save to basket','검색':'Search','시설 상세':'Facility details',
 '리스크 일정':'Risk dates','당월':'Current month','전체 지역':'All regions','시설 목록':'Facility list',
 '지역':'Region','주':'State','검색 결과':'Search results','미확인':'Unconfirmed','평가 없음':'Unrated',
 '저장한 기업·품목·이슈를 선택하고 메모를 더해 보고서를 만드세요.':'Select saved companies, products and issues, add notes and create a report.',
 '같은 검색 조건으로 지도와 시설 목록을 함께 살펴보세요.':'Search the map and facility list together.',
 '동일한 산업코드·연도·단위로 지역과 기간을 비교합니다.':'Compare regions using the same industry, year and unit.',
 '주소·산업·관련 조직을 공식 등록 자료와 대조하세요.':'Check the address and industry against the official record.',
 '선택 자료의 원문·메모·근거 스냅샷을 고정합니다. 자동으로 사실·위험·거래를 확정하지 않습니다.':'Reports preserve the selected sources and notes. Verify risk and transaction claims independently.',
 '시설 지도':'Facility map','시설명':'Facility name','시설 프로필':'Facility profile',
 '활동 주':'State','조사 경계·목록 범위':'Region','전체 주':'All states','선택 안 함':'All regions','지도 검색':'Search map',
 '현재 지도 안의 시설':'Sites in view','시설 상세 →':'Site details →','시설':'Facilities','기업·조직':'Companies','산업·지역':'Industries & regions',
 '다음 예정 일정':'Next scheduled event','일정 있는 달':'Months with events','다음':'Next','이전':'Previous',
 '리포트 빌더':'Report builder','보고서 제목':'Report title','이슈 연결':'Related issues','보고서':'Reports',
 '보고서 자료함에 저장':'Save to report workspace','원문 보기 ↗':'Open source ↗','저장됨':'Saved',
 '미국 관세 확인':'US tariff lookup','관련 통계 코드':'Related statistical code','코드 복사':'Copy code','복사 완료':'Copied',
 '탐색':'Search','연결·근거 패널':'Links and sources','공급망 분석':'Supply chain','기업 간 제품·서비스 관계':'Company relationships',
 '변경 사항 저장':'Save changes','포함 항목':'Contents','보고서 구성':'Report outline','선택 섹션':'Included sections',
 '닫기':'Close','이슈 조사':'Issue research','← 이슈 목록':'← All issues',
 '관련 일정':'Related dates','리포트에 담기':'Save to report','단독 리포트 만들기':'Create issue report',
 '무슨 일이 있었나':'What happened','공급망 영향':'Supply chain impact','한국 기업이 확인할 사항':'Checks for Korean businesses',
 '이슈 타임라인':'Timeline','관련 과거 사례':'Related history','사건 상태와 평가':'Status and assessment',
 '관련 지역·품목':'Regions and products','다음 확인·대응':'Next checks',
 '품목·기업·이슈 탐색':'Explore products, companies and issues','키워드 검색':'Search',
 '상세 필터 · 상태, 유형, 위험도':'Filters · status, category, risk','품목':'Products','기업':'Companies','이슈':'Issues',
 '산업':'Industry','품목 · HS 코드':'Product · HS code','전체 산업':'All industries',
 '관련 이슈와 원문':'Issues and sources','기업의 제품과 역할':'Companies and products','리스크 일정 →':'Risk calendar →',
 '← 탐색 결과':'← Search results','관심 품목 고정':'Pin product','관심 품목 해제':'Unpin product','보고서 자료함 →':'Report workspace →',
 '품목 리포트 만들기':'Create product report','리스크 요약':'Risk summary','관련 기업':'Companies','공개 관계':'Links',
 '과거·종료 이슈':'Past issues','관계 원문':'Sources','기업·공급망':'Supply chain','국가 흐름':'Trade flows',
 '리스크 캘린더':'Risk calendar','전체 일정':'All dates','★ 관심 일정':'★ Watchlist','관련 이슈 위험도':'Issue risk',
 '전체 유형':'All types','지역 미지정':'Unspecified','미평가':'Unrated','정상':'Normal','관심':'Watch','주의':'Caution','경보':'Alert',
 '월간 보기':'Month','목록 보기':'List','← 이전':'← Prev','다음 →':'Next →',
 '일정 1건 ICS':'Export event','이슈 상세 보기 →':'Issue details →',
 '☆ 관심 일정 추가':'☆ Watch event','★ 관심 일정 해제':'★ Unwatch event','메모 저장':'Save note',
 '리서치':'Research','저장 자료':'Saved items','보고서 자료함':'Report workspace','휴지통':'Trash','목록 CSV':'Export CSV',
 '보고서 종류':'Template','초안 만들기':'Create draft',
 '심층 조사 브리핑':'Research briefing','EWS 관찰 보고서':'EWS monitoring','핵심 인사이트':'Key insights',
 '보고서 편집':'Report editor','← 리서치 목록':'← Research','제목':'Title','변경 저장':'Save changes',
 '리포트 내보내기 ↓':'Export report ↓','저장된 보고서 미리보기':'Preview saved report','실시간 미리보기':'Live preview',
 '보고서에 포함할 시각화':'Charts to include','⠿ 순서 변경':'⠿ Reorder','포함':'Include','위로 ↑':'Up ↑','아래로 ↓':'Down ↓',
 '취소':'Cancel','내보내기':'Export','리포트 내보내기':'Export report','근거 정리':'Review evidence','분석에 사용할 근거':'Evidence to review',
 '메모·태그와 원문':'Notes, tags and sources','조사 메모':'Research notes','태그':'Tags','휴지통으로 이동':'Move to trash',
 '바구니에 저장됨':'Saved to basket','관심 목록':'Watchlist','☆ 관심 기업 추가':'☆ Watch company','★ 관심 기업 해제':'★ Unwatch company',
 '☆ 관심 이슈 추가':'☆ Watch issue','★ 관심 이슈 해제':'★ Unwatch issue','워싱턴':'Washington','북부 캘리포니아':'Northern California','알래스카':'Alaska','오리건':'Oregon','몬태나':'Montana','와이오밍':'Wyoming','아이다호':'Idaho'
};
const ivOriginalAttributes=new WeakMap();
const ivEnglishCopy={
 ...globalThis.ivExtraEnglish,
 ...ivLabels,
 '기업 브리핑 만들기':'Create company briefing','과거 영향':'Historical impact','확인할 사항':'Suggested check',
 '관련 기업에 대한 직접 영향은 추가 확인이 필요합니다.':'Direct company impact requires further evidence.',
 '적용 범위':'Scope','날짜':'Date','구분':'Type','공식 기록':'Official record',
 '공식 공개자료와 이 브라우저에 저장한 메모를 기준으로 작성했습니다.':'Prepared from public records and notes saved in this browser.',
 '기업 관계가 같은 제품·물량의 연속 이동이나 현재 공급 완료를 뜻하지 않습니다.':'Verify product continuity, volumes and delivery status separately.',
 '공급 기업':'Supplier','상대 기업':'Counterparty','관계':'Relationship','제품':'Product',
 '기업·품목·이슈 상세 화면에서 보고서에 쓸 자료를 저장하세요.':'Open a company, product or issue and save evidence for your report.',
 '휴지통이 비어 있습니다.':'Trash is empty.',
 '예: 반도체 기업·시설 조사':'Example — Semiconductor companies and facilities',
 '보고서 자료함':'Report workspace','자료 백업':'Back up workspace','백업 가져오기':'Restore backup',
 '자료와 보고서는 이 브라우저에만 저장됩니다.':'Your items and reports are stored in this browser.',
 '이번 달 요약':'This month','다음 일정':'Next event','메모 저장':'Save note',
 '회의·후속 조사 내용을 기록하세요.':'Add meeting notes or follow-up tasks.',
 '시설과 사업장':'Facilities and sites','기업별 사업장 원문':'Company site references',
 '기업 국가':'Company country','전체 국가':'All countries','사업장 소재 주':'US site location','초기화':'Reset',
 '공식 등록 좌표와 기업이 공개한 사업장 자료를 살펴보세요.':'Explore registered locations and company disclosures.',
 '기업명 검색':'Search companies','기업 검색':'Company search','산업 분야':'Industry','전체 산업':'All industries',
 '필터와 일치하는 기업이 없습니다.':'No companies match these filters.',
 '이 달에 조건과 일치하는 일정이 없습니다.':'No matching events this month.',
 '편집 후 저장한 버전을 내보냅니다. 다운로드에는 원문 링크와 자료 한계가 함께 포함됩니다.':'Exports include saved edits, source links and limitations.',
 '저장 좌표의 시설 위치 (위·경도)':'Facility locations by latitude and longitude',
 '기사·정책 원문과 조사 연결을 구분해 살펴보세요.':'Review original announcements and related research.',
 '질문 (선택)':'Question (optional)',
 '공개 이슈의 근거와 질문을 Google에 보냅니다. 무료 서비스는 입력을 모델 개선에 사용할 수 있습니다. 기밀·개인정보를 입력하지 마세요.':'This sends public evidence and your question to Google. The free service may use inputs to improve models. Keep personal and confidential information out of your question.',
 '사실':'Facts','근거':'Evidence','관계망 ↗':'Network ↗','공식 원문의 발표·기록':'Official announcements and records',
 '조사 제안':'Research suggestion','실제 영향이나 규제 적용 여부는 별도 확인이 필요합니다.':'Verify actual impacts and regulatory applicability separately.',
 '아래 경로는 공식 기업 관계를 따라 찾은 조사 연결입니다. 과거 이슈의 실제 파급이나 현재 피해를 뜻하지 않습니다.':'These research paths follow documented relationships. Evidence of historical or current impact requires separate verification.',
 '직접 언급':'Direct mention','주요 시설':'Key facilities','간접 연결':'Indirect link',
 '기업 연결은 거래 차질이나 피해를 입증하지 않습니다.':'Verify disruption or losses independently.',
 '관련 사건·관계가 이 기업의 피해를 입증하지는 않습니다.':'Confirm company-specific impacts with primary sources.',
 '조사 메모 (사용자 작성)':'Research notes','작성된 메모 없음':'No notes added','사건 원문 설명':'Event description','자료 해석':'Interpretation',
 '등록 주소 및 시설 정보':'Registered address and site details','등록 산업':'Registered industries','핵심 요약':'Summary',
 '보고 사업 분류':'Reported business classification','원문에서 확인한 사실':'Facts from the sources','시간·적용 범위':'Timing and scope',
 '과거·종료 사례입니다. 현재 경보에 해당하지 않습니다.':'This case documents a past event.',
 '저장된 자료와 조사 메모를 구성한 보고서입니다. 자동 위험 예측·법적 적용성·거래 확인 결과가 아닙니다.':'This report summarizes saved evidence and research notes. Risk forecasts, legal applicability and transactions require independent verification.',
 '원문 출처의 시점·관계 의미·공간 범위를 함께 확인해야 합니다.':'Check source dates, relationship definitions and geographic coverage.',
 '관찰 항목':'Points to monitor','섹션 및 차트 선택을 바꾼 경우 편집 화면에서 먼저 저장하세요.':'Save your section and chart selections before exporting.',
 'PDF는 인쇄 창에서 ‘PDF로 저장’을 선택하세요.':'Choose Save as PDF in the print dialog.',
 "IAM은 2024년 11월 4일 보잉 근로자들의 새 계약 가결과 파업 종료를 발표했다.": "On November 4, 2024, IAM announced that Boeing workers had ratified a new contract and ended their strike.",
 "2024년 파업 종료와 이후 실적 발표에 관한 과거 사례입니다. 분기 실적에는 파업 외 다른 요인도 포함됩니다.": "This historical case covers the end of the 2024 strike and subsequent earnings. Other factors also contributed to quarterly results.",
 "보잉은 2024년 4분기에 IAM 계약을 확정하고 737·767·777/777X 생산을 재개했다고 발표했다.": "Boeing reported finalizing the IAM contract and restarting production of the 737, 767 and 777/777X in the fourth quarter of 2024.",
 "보잉 실적 발표에서 생산 재개와 프로그램별 경과를 비교하고 IAM 합의 원문을 함께 읽으세요.": "Compare production updates by program in Boeing’s earnings release with the original IAM agreement.",
 "노동 중단과 계약이 해당 분기 실적에 영향을 주었으며 생산이 재개되었다.": "The work stoppage and contract affected quarterly results. Production subsequently resumed.",
 "2024년 1월 18일 공표된 AD는 특정 737-9에 검사와 해당 시정조치 완료 전 비행 금지를 규정했다. 긴급 AD는 1월 6일 발행되었다.": "The airworthiness directive published January 18, 2024 required specified 737-9 aircraft to remain grounded pending inspection and applicable corrective action. The emergency directive was issued January 6.",
 "171대는 2024년 발표 당시 대상입니다. 적용 범위는 해당 AD의 특정 737-9 기체이며 현재 운항 중지 대수를 뜻하지 않습니다.": "The figure of 171 aircraft refers to the 2024 announcement. Current grounding totals require a separate check.",
 "FAA는 1월 24일 당시 운항 중지된 171대의 검사·정비 절차와 기체별 복귀 조건을 발표하고 MAX 증산 승인을 제한했다.": "On January 24, the FAA set inspection, maintenance and individual return-to-service conditions for 171 grounded aircraft and restricted approval of MAX production increases.",
 "FAA 검사·정비 절차와 AD의 대상 기체·복귀 조건을 대조하세요.": "Compare the FAA procedures with the aircraft and return-to-service conditions covered by the directive.",
 "검사 및 해당 시정조치 후 복귀하도록 요구되었다.": "Affected aircraft had to undergo inspection and applicable corrective action before returning to service.",
 "2022년 발표에서 Idaho Power와 Micron은 40MW 태양광 사업 협력을 설명했으며 전력구매계약 승인을 요청했다고 밝혔다.": "In 2022, Idaho Power and Micron announced a proposed 40 MW solar project and said they had sought approval for a power purchase agreement.",
 "40MW는 2022년 발표한 사업 계획 규모입니다. 가동 완료·현재 공급량은 이 발표로 확인되지 않습니다. CHIPS 지원액은 최대 약정 규모이며 지급 완료액과 다릅니다.": "The 40 MW figure describes the proposed project. Its operating status and current output require separate verification. The CHIPS figure is the maximum award commitment.",
 "상무부는 2024년 12월 10일 아이다호·뉴욕 프로젝트를 위한 최대 61억 6,500만 달러의 CHIPS 직접 지원을 발표했다. 지급은 프로젝트 마일스톤에 연계된다.": "On December 10, 2024, the Commerce Department announced up to $6.165 billion in direct CHIPS funding for Idaho and New York projects. Payments depend on project milestones.",
 "전력 사업 발표의 승인·가동 조건과 CHIPS 지원의 프로젝트 마일스톤을 살펴보세요.": "Check the power project’s approvals and operating conditions alongside the milestones for CHIPS funding.",
 "2023년 최종 가드레일 발표는 CHIPS 인센티브 수혜자의 우려국 반도체 제조 투자 및 특정 연구·기술 라이선싱 제한을 설명한다. 주요 제조 투자 제한은 지원일로부터 10년이다.": "The 2023 final CHIPS guardrails restrict certain semiconductor investments, research and technology licensing in countries of concern. Key manufacturing investment restrictions run for ten years from the award date.",
 "수혜 기업의 정책 조사 맥락입니다. 특정 거래의 규정 위반이나 공급 중단을 뜻하지 않으며 계약별 적용 기간은 별도입니다.": "This policy applies to research on award recipients. Transaction-specific violations, supply disruptions and contractual periods require separate evidence.",
 "Micron의 2024년 CHIPS 지원 발표는 기업별 조사에 연결할 근거가 되지만 특정 거래의 규정 위반을 입증하지 않는다.": "Micron’s 2024 CHIPS award provides a starting point for company research. A specific violation would require transaction-level evidence.",
 "NIST 가드레일 원문과 FAQ에서 우려국 투자·연구·라이선싱 범위를 확인하세요.": "Check the NIST guardrails and FAQs for the scope of investment, research and licensing restrictions.",
 "규칙은 Food Traceability List 대상 식품을 제조·가공·포장·보관하는 일정 주체의 중요 추적사건 및 핵심 데이터 기록을 다루며 예외가 존재한다.": "The rule requires certain businesses that manufacture, process, pack or hold foods on the Food Traceability List to record key data for critical tracking events. Exemptions apply.",
 "2028년 7월 20일은 FAQ의 의회 지시에 따른 집행 금지 기준입니다. 준수일 연장은 제안으로 설명되어 있습니다. 식품 종류·사업상 역할·예외에 따라 대상이 달라집니다.": "The FAQ identifies July 20, 2028 as the enforcement threshold under congressional direction. It describes the compliance-date extension as proposed. Coverage depends on food, business role and exemptions.",
 "FDA FAQ는 준수일을 2028년 7월 20일로 연장하는 제안과, 같은 날 이전 집행을 하지 말라는 의회 지시를 구분한다. FDA는 의회 지시를 따르겠다고 설명한다.": "The FDA FAQ distinguishes the proposed July 20, 2028 compliance date from congressional direction to defer enforcement until that date. FDA said it would comply with that direction.",
 "FDA의 FTL 목록·사업상 역할·예외와 FAQ의 집행 기준을 대조하세요.": "Check the FDA food list, business roles, exemptions and enforcement guidance against the circumstances of the business.",
 "마이크론": "Micron Technology",
 "인텔": "Intel Corporation",
 "론자": "Lonza",
 "로슈": "Roche",
 "제넨텍": "Genentech",
 "엔비디아": "NVIDIA",
 "SK하이닉스": "SK hynix",
 "SK하이닉스 아메리카": "SK hynix America Inc.",
 "삼성전자": "Samsung Electronics",
 "한국항공우주산업": "Korea Aerospace Industries",
 "보잉": "The Boeing Company",
 "대한항공": "Korean Air",
 "마이크로소프트": "Microsoft",
 "아마존": "Amazon",
 "우마틸라 전력협동조합": "Umatilla Electric Cooperative",
 "L&H 인더스트리얼": "L&H Industrial",
 "레조논": "Resonon",
 "브리저 포토닉스": "Bridger Photonics",
 "JAG 케치칸": "JAG Ketchikan",
 "알래스카 산업개발수출청": "Alaska Industrial Development and Export Authority",
 "코노코필립스": "ConocoPhillips",
 "시반예 스틸워터": "Sibanye-Stillwater",
 "웨이어하우저": "Weyerhaeuser",
 "램웨스턴": "Lamb Weston",
 "RDO 프로즌": "RDO Frozen Co.",
 "퍼시픽 시푸드": "Pacific Seafood",
 "트라이던트 시푸드": "Trident Seafoods",
 "실버베이 시푸드": "Silver Bay Seafoods",
 "E.C.필립스": "E.C. Phillips & Son",
 "칼파인": "Calpine",
 "아이다호 파워": "Idaho Power",
 "시에라 퍼시픽": "Sierra Pacific Industries",
 "노스웨스트 시포트 얼라이언스": "Northwest Seaport Alliance",
 "오클랜드항": "Port of Oakland",
 "헤드워터스 허브": "Headwaters Hub",
 "토트 마리타임 알래스카": "TOTE Maritime Alaska",
 "매트슨": "Matson",
 "알래스카 철도": "Alaska Railroad",
 "HPE": "Hewlett Packard Enterprise",
 "브리스톨대학교": "University of Bristol",
 "엑슨모빌": "ExxonMobil",
 "유니퍼": "Uniper",
 "TSMC": "Taiwan Semiconductor Manufacturing Company",
 "앰코": "Amkor Technology",
 "폭스콘": "Hon Hai Technology Group / Foxconn",
 "킨서스": "Kinsus Interconnect Technology",
 "삼성전기": "Samsung Electro-Mechanics",
 "SPIL": "Siliconware Precision Industries",
 "이비덴": "IBIDEN",
 "KYEC": "King Yuan Electronics",
 "델 테크놀로지스": "Dell Technologies",
 "AMD": "Advanced Micro Devices",
 "AWS": "Amazon Web Services",
 "앤트로픽": "Anthropic",
 "버텍스": "Vertex Pharmaceuticals",
 "NASA": "National Aeronautics and Space Administration",
 "존슨 매티": "Johnson Matthey",
 "우드톤": "Woodtone",
 "제임스 하디": "James Hardie",
 "보이시 캐스케이드": "Boise Cascade",
 "아르셀로미탈": "ArcelorMittal",
 "베스타스": "Vestas",
 "바텐폴": "Vattenfall",
 "맥도날드": "McDonalds",
 "코스트코": "Costco Wholesale",
 "머스크": "A.P. Moller Maersk",
 "스타벅스": "Starbucks",
 "에어버스": "Airbus",
 "GE 에어로스페이스": "GE Aerospace",
 "일본항공": "Japan Airlines",
 "NOAA": "National Oceanic and Atmospheric Administration",
 "오라클": "Oracle",
 "메타": "Meta",
 "새크라멘토 전력공사": "Sacramento Municipal Utility District",
 "머스크 에어 카고": "Maersk Air Cargo",
 "반도체": "Semiconductors",
 "AI·ICT": "AI and ICT",
 "항공우주": "Aerospace",
 "바이오·헬스": "Biotechnology and health",
 "포토닉스·광학": "Photonics and optics",
 "첨단·일반 제조": "Advanced and general manufacturing",
 "석유·가스": "Oil and gas",
 "광업·핵심광물": "Mining and critical minerals",
 "전력·재생에너지": "Power and renewable energy",
 "임산업": "Forest products",
 "농식품": "Agriculture and food",
 "수산": "Fisheries",
 "물류·항만": "Logistics and ports",
 "신선·냉장 대서양연어·다뉴브연어": "Fresh or chilled Atlantic and Danube salmon",
 "풍력터빈·타워용 강재": "Steel for wind turbines and towers",
 "항공기 엔진": "Aircraft engines",
 '보잉 IAM 파업 종료와 생산 재개':'Boeing IAM strike ends and production resumes',
 '737-9 검사·시정조치와 MAX 증산 제한의 경과':'737-9 inspections, corrective actions and MAX production limits',
 '마이크론 아이다호 증설과 전력 조달 계획':'Micron’s Idaho expansion and power procurement plans',
 'CHIPS 수혜자의 해외 투자·기술협력 제한':'Overseas investment and technology restrictions for CHIPS recipients',
 '식품 추적기록 규칙과 2028년 집행 유예 기준':'Food traceability records and the 2028 enforcement deferral',
 '발생 경위':'Reported event','확인된 과거 영향':'Documented past impact','확인할 사항':'Suggested check',
 '추가 근거 필요':'Further evidence needed','메모':'Notes','제목':'Title','출처':'Sources','전체':'All',
 '원문':'Source','다시 시도':'Retry','닫기':'Close','취소':'Cancel','저장':'Save',
 '키워드 검색':'Keyword search','품목·기업·이슈 검색':'Search products, companies and issues',
 '시설·관련 조직명':'Facility or organization','검색 결과로 돌아가기':'Back to results',
 '이 달에 조건과 일치하는 일정이 없습니다.':'No matching events this month.'
};
let ivTranslator=null;
function ivPrepareEnglish(){
 // Translation stays on-device. Start during the language button gesture.
 if(!ivTranslator && globalThis.Translator){
  ivTranslator=Translator.create({sourceLanguage:'ko',targetLanguage:'en'}).catch(()=>null);
 }
}
function ivEnglish(value){
 const text=value.trim();
 const caption=text.match(/^공식 발표와 시행 예정일을 확인하세요[.] 기준일 ([0-9-]+)$/);
 if(caption)return 'Announcements and effective dates as of '+caption[1];
 if(Object.hasOwn(ivEnglishCopy,text))return value.replace(text,ivEnglishCopy[text]);
 const dynamic=text
  .replace(/이번 달 요약 · (\d+)건/,'This month · $1 events')
  .replace(/다음 일정 · /,'Next event · ')
  .replace(/^([0-9]+[.] )(.+)$/,(m,n,t)=>n+(ivEnglishCopy[t]||t))
  .replace(/^(.+) ↗$/,(m,t)=>(ivEnglishCopy[t]||t)+' ↗')
  .replace(/^(.+) 기업 관계도$/,(m,t)=>(ivEnglishCopy[t]||t)+' company network')
  .replace(/섹션 제목 (\d+)/g,'Section heading $1')
  .replace(/본문 (\d+)/g,'Body $1')
  .replace(/(\d+)단계 조사 연결/g,'$1-hop research link')
  .replace(/원본 기사·공식 발표/g,'Original articles and announcements')
  .replace(/^.*관련 거래가 있다면 계약 상대방과 적용 기간이 원문에 명시된 범위에 포함되는지 확인하세요[.]$/,'For relevant transactions, check the counterparties and effective dates against the source.')
  .replace('계약 상대방과 적용 기간이 원문에 명시된 범위에 포함되는지 확인하세요.','Check counterparties and effective dates against the source.')
  .replace(/저장된 관계 (\d+)건/g,'Saved relationships ($1)')
  .replace(/(\d+)개 선택/g,'$1 selected')
  .replace(/원문 (\d+)개/g,'$1 sources')
  .replace(/원문 (\d+)/g,'Source $1')
  .replace(/버전 (\d+)/g,'Version $1')
  .replace(/관련 통계 HS/g,'Related HS code')
  .replace(/(\d{4})년/g,'$1')
  .replace(/개인 조사 메모/g,'Personal notes')
  .replace(/ICS 파일은 선택한 필터의 전체 기간 일정 (\d+)건을 포함합니다./,'The ICS file includes all $1 matching events.')
  .replace(/NAICS (\S+) · 2017 분류 · CBP 고용주 사업체. 미공개·결측은 0으로 처리하지 않습니다./,'NAICS $1 · 2017 classification · CBP employers. Missing or suppressed values are excluded.')
  .replace(/^(.+) 조사 보고서$/,(m,title)=>(ivEnglishCopy[title]||title)+' research report')
  .replace(/^(.+)의 공급·수요 연결$/,(m,name)=>(ivEnglishCopy[name]||name)+' supply and demand links');
 if(dynamic!==text)return ivEnglish(dynamic)||dynamic;
 const number=text.match(/^(\d[\d,]*)(건|개|곳|단계|명|회|개사)$/);
 if(number)return number[2]==='단계'?number[1]+' hops':number[1];
 const parts=text.split(/(\n+| · | → )/);
 if(parts.length>1 && !parts.includes(text)){
  const joined=parts.map(part=>ivEnglish(part)||part).join('');
  if(!/[가-힣]/.test(joined))return joined;
 }
 return null;
}
function ivLocalizeValue(owner,key,value,write,read,en){
 if(!value)return;
 let entries=ivOriginalAttributes.get(owner);
 if(!entries){entries=new Map();ivOriginalAttributes.set(owner,entries);}
 const previous=entries.get(key);
 if(!en){
  if(previous?.english===value)write(previous.original);
  entries.delete(key);
  return;
 }
 if(previous?.english===value||previous?.original===value||!/[가-힣]/.test(value))return;
 const record={original:value,english:null};
 entries.set(key,record);
 function apply(result){
  if(!result||!ivHomeEn()||entries.get(key)!==record||read()!==value)return;
  record.english=result;
  write(result);
 }
 const exact=ivEnglish(value);
 if(exact){apply(exact);return;}
 if(ivTranslator)ivTranslator.then(model=>model?.translate(value)).then(apply).catch(()=>{});
}
function ivTranslateControls(root,en){
 if(document.title)ivLocalizeValue(document,'title',document.title,v=>{document.title=v;},()=>document.title,en);
 document.documentElement.lang=en?'en':'ko';
 function visit(el){
  if(el.closest('script,style,textarea,[contenteditable=true],[translate=no]'))return;
  for(const attr of ['placeholder','title','aria-label','alt']){
   if(el.hasAttribute(attr))ivLocalizeValue(el,attr,el.getAttribute(attr),v=>el.setAttribute(attr,v),()=>el.getAttribute(attr),en);
  }
  for(const node of el.childNodes){
   if(node.nodeType===Node.TEXT_NODE)ivLocalizeValue(node,'text',node.data,v=>{node.data=v;},()=>node.data,en);
  }
 }
 if(root.nodeType===Node.ELEMENT_NODE)visit(root);
 root.querySelectorAll('*').forEach(visit);
}
document.addEventListener('DOMContentLoaded',()=>{
 if(ivHomeEn())ivPrepareEnglish();
 ivTranslateControls(document.body,ivHomeEn());
 new MutationObserver(records=>{
  if(!ivHomeEn())return;
  const roots=new Set();
  for(const r of records){
   if(r.type==='childList'){
    for(const n of r.addedNodes)roots.add(n.nodeType===1?n:n.parentElement);
   }else roots.add(r.target.nodeType===1?r.target:r.target.parentElement);
  }
  for(const root of roots)if(root?.isConnected)ivTranslateControls(root,true);
 }).observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['title','aria-label','placeholder','alt']});
});
function ivFlowHeader(token){
 const view=$('view');
 view.insertAdjacentHTML('afterbegin',ivHomeHeader(ivHomeEn())+`<div class="iv-flow-title"><h1>${esc($('page-title').textContent)}</h1><p>${esc($('page-description').textContent)}</p></div>`);
 function bindLanguage(){
  const toggle=$('iv-language');
  toggle.onclick=event=>{
   if(!event.target.dataset.lang||event.target.getAttribute('aria-pressed')==='true')return;
   const en=!ivHomeEn();
   if(!ivStore('kotra-home-en',en))return;
   if(en)ivPrepareEnglish();
   ivTranslateControls(document.body,en);
   view.querySelector('.iv-mast').outerHTML=ivHomeHeader(en);
   ivTranslateControls(view,en);
   if($('workspace-map')){render();return;}
   $('report-editor')?.dispatchEvent(new Event('iv-language-change'));
   bindLanguage();ivHomeCount(token);
  };
 }
 bindLanguage();
 queueMicrotask(()=>{if(token===generation&&ivHomeEn())ivTranslateControls(view,true);});
 ivHomeCount(token);
}
async function ivHomeCount(token){
 try{
  const data=await get('/api/workspace/research/items');
  if(token!==generation||!$('iv-saved-count'))return;
  const count=data.rows.filter(row=>!row.deleted).length;
  $('iv-saved-count').textContent=count;
  $('iv-saved-count').hidden=!count;
 }catch{ /* Keep the research link available if the count cannot load. */ }
}
function ivHomeStory(i,region,en,c){
 const level=ivIssueRisk(i);
 const label=level?({normal:'Normal',watch:'Watch',caution:'Caution',alert:'Alert'})[level]:
  ({historical:'Historical',resolved:'Resolved',monitoring:'Monitoring',upcoming:'Upcoming'})[i.status];
 return `<article class="iv-brief"><div>${en&&label?`<span class="iv-status iv-${esc(level||i.status)}">${label}</span>`:ivBadge(i)}
 <time>${esc(i.timeline.at(-1)?.date||'')}</time></div>
 <h3>${link(ivUrl(i.id,{region}),i.title)}</h3>
 <div class="iv-brief-links">${(i.product_ids||[]).slice(0,3).map(id=>link(ivProduct(id),ivProductName(c,id))).join('')}</div></article>`;
}
function ivHomeDays(asOf,rows,en){
 const fmt=new Intl.DateTimeFormat(en?'en-US':'ko-KR',{weekday:'short',timeZone:'UTC'});
 return Array.from({length:14},(_,n)=>{
  const day=new Date(asOf+'T00:00:00Z');
  day.setUTCDate(day.getUTCDate()+n);
  const iso=day.toISOString().slice(0,10),count=rows.filter(r=>r.date===iso).length;
  return `<a href="/events?view=calendar&month=${iso.slice(0,7)}" aria-label="${iso} · ${count}${en?' events':'건'}" class="${count?'has-event':''}">
   <span>${fmt.format(day)}</span><strong>${day.getUTCDate()===1||!n?day.getUTCMonth()+1+'/':''}${day.getUTCDate()}</strong></a>`;
 }).join('');
}
function ivCompanyRanking(c,entities){
 const counts=new Map();
 for(const edge of c.relationships){
  if(!edge.evidence?.some(e=>safeUrl(e.url)))continue;
  for(const id of new Set([edge.from,edge.to]))counts.set(id,(counts.get(id)||0)+1);
 }
 return entities.map(n=>({n,count:counts.get(n.id)||0}))
  .sort((a,b)=>b.count-a.count||a.n.name.localeCompare(b.n.name,'ko'));
}
function ivBrowseHome(c,region,product,en){
 const t=(ko,english)=>en?english:ko;
 const entities=c.entities.filter(n=>(!region||ivCompanyRegions(c,n.id).some(key=>ivRegions(region).includes(key)))&&(!product||n.products.includes(product)));
 const ranked=ivCompanyRanking(c,entities).filter(r=>r.count);
 const industries=c.industries.filter(i=>entities.some(n=>n.industries.includes(i.industry_id)));
 const browse=new URLSearchParams();
 if(region)browse.set('region',region);
 const productRow=c.products.find(item=>item.product_id===product);
 if(productRow)browse.set('q',productRow.product_name);
 const empty=`<p>${t('해당 조건에 연결된 자료가 없습니다.','No matching records.')} ${link('/discovery',t('전체 탐색 →','Explore all →'))}</p>`;
 return `<section class="iv-browse">
  <div class="iv-section-head"><div class="iv-switch" role="group" aria-label="${t('탐색 대상','Browse by')}">
  <button type="button" aria-pressed="true" aria-controls="iv-featured">${t('기업','Companies')}</button>
  <button type="button" aria-pressed="false" aria-controls="iv-industries">${t('산업','Industries')}</button></div>
  ${link('/discovery?'+browse,t('전체 탐색 →','Explore all →'))}</div>
  <div id="iv-featured"><p class="iv-caption">${t('선택 조건에 맞는 기업·기관을 전체 자료의 원문 연결 관계 수로 정렬했습니다. 기업 규모 순위가 아닙니다.','Matching organizations ranked by sourced relationships across the catalog. Counts do not indicate company size.')}</p>
   <div class="iv-browse-grid">${ranked.slice(0,6).map(({n,count})=>`<button data-company="${esc(n.id)}"><span><strong>${esc(en&&n.name_en||n.name)}</strong><small>${esc(n.role||n.country)}</small></span><b>${count} ↗</b></button>`).join('')||empty}</div></div>
  <div id="iv-industries" hidden><p class="iv-caption">${t('산업을 선택해 관련 기업과 품목을 확인하세요.','Select an industry to see related companies and products.')}</p>
  <div class="iv-browse-grid">${industries.map(i=>{
   const params=new URLSearchParams(browse);params.set('industry',i.industry_id);
   return `<a href="/discovery?${esc(params.toString())}"><strong>${esc(i.industry_name)}</strong><b>${entities.filter(n=>n.industries.includes(i.industry_id)).length} →</b></a>`;
  }).join('')||empty}</div></div></section>`;
}
function ivBindBrowse(){
 const buttons=[...document.querySelectorAll('.iv-switch button')];
 for(const b of buttons)b.onclick=()=>{
  for(const option of buttons){
   option.setAttribute('aria-pressed',String(b===option));
   $(option.getAttribute('aria-controls')).hidden=b!==option;
  }
 };
}
async function renderInvestigationHome(token){
 const d=await ivData();if(token!==generation)return;const c=d.catalog,p=new URLSearchParams(query());if(!p.has('region'))p.set('region','US-WA');const region=p.get('region'),filters=Object.fromEntries(p),matched=d.issues.filter(i=>ivMatch(i,filters,c));
 const local=matched.filter(i=>!region||i.region_ids?.some(r=>ivRegions(region).includes(r))),external=matched.filter(i=>!local.includes(i));
 const en=ivHomeEn(),t=(ko,english)=>en?english:ko;
 const upcoming=ivCalendarRows(d.issues,d.as_of,d.calendar?.rows).filter(r=>r.days>=0&&(!p.get('product')||r.product_ids?.includes(p.get('product')))),dates=upcoming.slice(0,5),interests=ivStorage('kotra-sc-dates',[]),due=dates.filter(r=>interests.includes(r.id)&&r.days<=30);
 title('종합 현황','지역의 이슈를 발견하고, 관심 품목의 공급망으로 이어가세요.');
 $('view').innerHTML=`${ivHomeHeader(en)}<section class="iv-lead">
 <h1 class="sr-only">공급망 리스크 현황</h1>
 <div class="iv-lead-search">
 <div class="iv-modes" role="group" aria-label="${t('검색 방식','Search mode')}">
 <button type="button" aria-pressed="true">${t('키워드','Keyword')}</button><button type="button" aria-pressed="false">${t('근거 분석','Evidence')}</button></div>
 <form id="iv-home-search"><div><input required type="search" id="iv-home-q" aria-label="${t('품목·기업·이슈 검색','Search products, companies or issues')}" placeholder="${t('품목, 기업 또는 이슈를 검색하세요','Search products, companies or issues')}" maxlength="160"><button class="primary">${t('검색 →','Search →')}</button></div></form>
 </div><p id="iv-search-note" hidden>${t('저장한 자료를 바탕으로 분석합니다. 다음 화면에서 근거를 확인하세요.','Review your saved sources on the next screen.')}</p></section>
 ${ivFilters(c,p,{home:true})}${due.length?`<aside class="iv-due" role="status">관심 일정이 다가옵니다. ${due.map(r=>link(r.issue_id?ivUrl(r.issue_id):r.sources?.[0]?.url||'/issues',r.title+' · D−'+r.days)).join(' · ')}</aside>`:''}<div class="iv-home-layout"><section class="iv-geography"><div class="iv-section-head"><div><p class="eyebrow">${t('이슈 발생 권역','Regional issues')}</p><h2>${esc((en?ivRegionNames:regions)[region]||t('7개 조사 권역','All seven regions'))}</h2></div>${link(region?'/map?region='+region:'/map',t('시설 지도 ↗','Facilities ↗'))}</div><div class="iv-areas">${Object.entries(regions).map(([key,name])=>{
 const params=new URLSearchParams(p);params.set('region',key);
 const total=d.issues.filter(i=>i.region_ids?.some(r=>ivRegions(key).includes(r))).length;
 return `<a href="/dashboard?${esc(params.toString())}" aria-current="${region===key}" title="${esc(en?ivRegionNames[key]:name)} · ${total}">${key==='US-CA-NORTH'?'N. CA':key.slice(3)} <b>${total}</b></a>`;
 }).join('')}</div><div id="iv-home-map" aria-label="이슈 조사 권역 지도"></div><div class="iv-map-key">${(en?['Unrated','Normal','Watch','Caution','Alert']:['미평가','정상','관심','주의','경보']).map((v,i)=>`<span><i style="background:${['#cbd5e1','#93aee9','#67bf86','#fac34b','#ed6767'][i]}"></i>${v}</span>`).join('')}</div><small>${t('색상은 진행·예정 이슈의 최고 등급입니다.','Color shows the highest current or upcoming rating.')}</small><p class="iv-caption">${t("이슈 수에는 과거 사례가 포함됩니다.","Counts include past issues.")}</p><div id="iv-pinned">${ivProductStrip(c)}</div></section><section class="iv-story-feed"><div class="iv-section-head"><div><p class="eyebrow">${t('선택 지역에서','Selected region')}</p><h2>${t('사건과 정책의 흐름','Issues and policies')}</h2></div>${link('/issues',t('전체 이슈 →','All issues →'))}</div>${local.map(i=>ivHomeStory(i,region,en,c)).join('')||`<p class="iv-empty">${t('선택한 조건의 지역 이슈 원문을 찾지 못했습니다. 전체 지역이나 다른 품목으로 넓혀보세요.','No regional issues match. Try all regions or another product.')}</p>`}<section class="iv-external"><h2>${t('관련 지역 이슈','Related regional issues')}</h2><p class="iv-caption">${t('공식 기업 관계로 연결된 조사 대상입니다. 실제 피해가 전파됐다는 뜻은 아닙니다.','Business links alone do not establish an impact.')}</p>${external.map(i=>ivHomeStory(i,region,en,c)).join('')||`<p>${link('/issues',t('다른 지역 이슈 탐색 →','Browse other regions →'))}</p>`}</section></section></div>
 <section class="iv-upcoming"><div class="iv-section-head"><h2>${t('다가오는 변화','Upcoming events')}</h2>${link('/events?view=calendar',t('달력 열기 →','Open calendar →'))}</div><p class="iv-caption">${t('자료 기준일','Data as of')} ${esc(d.as_of)} · ${t('날짜를 누르면 해당 월의 달력이 열립니다.','Select a date to open its month.')}</p><div class="iv-days">${ivHomeDays(d.as_of,upcoming,en)}</div>
 ${dates.length&&dates[0].days>=14?`<p class="iv-caption">${t('14일 이내 등록된 일정 없음 · 이후 예정된 일정','No events in this 14-day window · Later events')}</p>`:''}
 <ol class="iv-date-strip">${dates.map(r=>`<li><time>${esc(r.date)}</time><span>${esc(r.kind)} · D−${r.days}</span>${link(r.issue_id?ivUrl(r.issue_id):r.sources?.[0]?.url||'/issues',r.title)}</li>`).join('')||(en?'<li>No upcoming dates recorded.</li>':'<li>등록된 예정 일정이 없습니다.</li>')}</ol></section>
 ${ivBrowseHome(c,region,p.get('product'),en)}
 <section class="section-gap">${(local[0]||external[0])?`<div class="iv-section-head"><h2>${t('이슈에서 기업 관계로','Companies linked to the issue')}</h2>${link(ivUrl((local[0]||external[0]).id),t('이슈 조사 →','View issue →'))}</div>${ivIssueGraph(c,local[0]||external[0])}`:''}</section>
 <section class="section-gap"><div class="iv-section-head"><h2>${t('품목에서 공급망으로','Product supply chains')}</h2>${link('/discovery?view=products',t('모든 품목 →','All products →'))}</div><div id="iv-ribbon" class="iv-product-ribbon">${ivRibbon(c,region)}</div></section>`;
 ivBindFilters('/dashboard');
 ivBindBrowse();if(en)ivTranslateControls($('view'),true);
 ivHomeCount(token);
 $('iv-language').onclick=event=>{
  if(!event.target.dataset.lang||event.target.getAttribute('aria-pressed')==='true')return;
  try{localStorage.setItem('kotra-home-en',JSON.stringify(!en));}
  catch{return notice('브라우저 저장 공간을 확인하세요.');}
  if(!en)ivPrepareEnglish();
  ivTranslateControls(document.body,!en);
  navigate('/dashboard?'+query(),true);
 };
 if(en){
  document.querySelector('label[for=iv-region]').textContent='Region';
  document.querySelector('label[for=iv-product]').textContent='Product';
  for(const option of $('iv-region').options)if(ivRegionNames[option.value])option.textContent=ivRegionNames[option.value];
  $('iv-region').options[0].textContent='All regions';
  $('iv-product').options[0].textContent='All products';
  $('iv-filters').querySelector('button').textContent='Apply';
  $('iv-filters').querySelector('a').textContent='Calendar';
 }

 $('iv-edit-pins').onclick=()=>ivEditPins(c,region);
 const modes=[...$('view').querySelectorAll('.iv-modes button')],input=$('iv-home-q');
 let analysis=false;
 modes.forEach((button,index)=>button.onclick=()=>{
  analysis=index===1;
  modes.forEach(m=>m.setAttribute('aria-pressed',String(m===button)));
  input.placeholder=analysis?t('저장한 근거에 대해 무엇이 궁금하신가요?','Ask about your saved evidence'):t('품목, 기업 또는 이슈를 검색하세요','Search products, companies or issues');
  input.setAttribute('aria-label',input.placeholder);
  $('iv-search-note').hidden=!analysis;
  $('iv-home-search').querySelector('button').textContent=analysis?t('분석 열기 →','Review →'):t('검색 →','Search →');
  input.focus();
 });
 $('iv-home-search').onsubmit=e=>{
  e.preventDefault();
  const q=input.value.trim();
  if(!q)return input.focus();
  if(analysis){
   ivPendingQuestion=q;
   navigate('/research?mode=analysis');
  }else navigate('/discovery?'+new URLSearchParams({q,...(region?{region}:{})}));
 };
 scBindCompanies($('view'));await ivMap('iv-home-map',region,d.issues,c,token);
}
function ivGuidedSearch(c,p,products){
 function choice(key,value,name){
  const next=new URLSearchParams(p);
  if(value)next.set(key,value);else next.delete(key);
  return `<a href="/discovery?${esc(next.toString())}" aria-current="${(p.get(key)||'')===value}">${esc(name)}<span>›</span></a>`;
 }
 const path=Object.fromEntries(['region','industry','q','kind','status','risk'].filter(k=>p.get(k)).map(k=>[k,p.get(k)]));
 return `<section class="iv-guide" aria-label="단계별 품목 탐색">
 <div><h2><b>1</b> 지역</h2>${choice('region','','전체 지역')}${Object.entries(regions).map(([id,name])=>choice('region',id,name)).join('')}</div>
 <div><h2><b>2</b> 산업</h2>${choice('industry','','전체 산업')}${c.industries.map(i=>choice('industry',i.industry_id,i.industry_name)).join('')}</div>
 <div id="iv-results-products"><h2><b>3</b> 품목 · HS 코드 <small>${products.length}개</small></h2>
 ${products.map(item=>`<a href="${esc(ivProduct(item.product_id,path))}"><strong>${esc(item.product_name)}</strong><span>${item.related_hs6?'HS '+esc(item.related_hs6):'상세'} →</span></a>`).join('')||'<p>선택한 조건에 맞는 품목이 없습니다. <a href="/discovery">전체 보기 →</a></p>'}</div></section>`;
}
async function renderInvestigationDiscovery(token){
 const d=await ivData();if(token!==generation)return;const c=d.catalog,p=query(),filters=Object.fromEntries(p),q=(p.get('q')||'').toLowerCase(),industry=p.get('industry')||'',region=p.get('region')||'';
 const issues=d.issues.filter(i=>ivMatch(i,filters,c));
 const companies=c.entities.filter(n=>(!q||[n.name,n.name_en,n.aliases,n.id,n.profile?.overview,...n.product_labels].join(' ').toLowerCase().includes(q))&&(!industry||n.industries.includes(industry))&&(!region||ivCompanyRegions(c,n.id).some(r=>ivRegions(region).includes(r)))&&(!p.get('product')||n.products.includes(p.get('product'))));
 const eligible=c.entities.filter(n=>(!industry||n.industries.includes(industry))&&(!region||ivCompanyRegions(c,n.id).some(r=>ivRegions(region).includes(r))));
 const productIds=new Set(eligible.flatMap(n=>n.products));
 for(const issue of issues)for(const id of issue.product_ids||[])productIds.add(id);
 const products=c.products.filter(item=>(!q||[item.product_name,item.related_hs6,item.product_id].join(' ').toLowerCase().includes(q))
  &&((!industry&&!region)||productIds.has(item.product_id)));
 title('품목·기업·이슈 탐색','어디에서 시작해도 지역·산업·제품과 공식 근거로 이어집니다.');
 $('view').innerHTML=`<form id="iv-search" class="iv-search"><label class="sr-only" for="iv-q">품목·기업·이슈 검색</label><input id="iv-q" value="${esc(p.get('q')||'')}" placeholder="품목명·기업·HS 코드·이슈를 입력하세요" maxlength="160"><button class="primary">키워드 검색</button>${link('/research?mode=analysis','저장 근거 분석','button')}</form><details class="iv-more-filters"><summary>상세 필터 · 상태, 유형, 위험도</summary>${ivFilters(c,p)}</details><nav class="iv-anchor-nav"><a href="#iv-results-products">품목</a><a href="#iv-results-issues">이슈</a><a href="#iv-results-companies">기업</a>${typeof publicRead==='undefined'?'<a href="/discovery?registry=1">시설·SEC 원본 탐색 ↗</a>':''}</nav>${ivGuidedSearch(c,p,products)}<section id="iv-results-issues" class="section-gap"><div class="iv-section-head"><h2>관련 이슈와 원문</h2>${link('/events?view=calendar','리스크 일정 →')}</div>${issues.map(i=>ivIssueCard(i,c,region?{region}:{})).join('')||'<p class="iv-empty">해당 조건에 연결된 이슈가 없습니다. 기업·품목 원문에서도 조사를 이어갈 수 있습니다.</p>'}</section><section id="iv-results-companies" class="section-gap"><div class="iv-section-head"><h2>기업의 제품과 역할</h2></div><div class="sc-company-grid">${ivCompanyRanking(c,companies).map(({n})=>scCompanyCard(n)).join('')||'<p>기업명 또는 전체 지역으로 다시 찾아보세요.</p>'}</div></section>`;
 ivFlowHeader(token);
 $('iv-search').insertAdjacentHTML('beforebegin',ivWatchList(c,d.issues));
 ivBindFilters('/discovery');$('iv-search').onsubmit=e=>{e.preventDefault();const next=new URLSearchParams(p);next.set('q',$('iv-q').value);navigate('/discovery?'+next);};scBindCompanies($('view'));
}
function ivWatchButton(button,key,id,label){
 const ids=new Set(ivStorage(key,[]));
 function draw(){
  const active=ids.has(id);
  const caption=(active?'★ ':'☆ ')+label+(active?' 해제':' 추가');
  button.textContent=ivHomeEn()?ivLabels[caption]||caption:caption;
  button.setAttribute('aria-pressed',String(active));
 }
 draw();
 button.onclick=()=>{
  const active=ids.has(id);
  if(active)ids.delete(id);else ids.add(id);
  if(!ivStore(key,[...ids])){if(active)ids.add(id);else ids.delete(id);return;}
  draw();
 };
}
function ivWatchList(c,issues){
 const watched=c.entities.filter(n=>ivStorage('iv-companies',[]).includes(n.id));
 const saved=issues.filter(i=>ivStorage('iv-issues',[]).includes(i.id));
 if(!watched.length&&!saved.length)return '';
 return `<section class="iv-watch"><strong>관심 목록</strong>
  ${watched.map(n=>`<button data-company="${esc(n.id)}">★ ${esc(n.name)}</button>`).join('')}
  ${saved.map(i=>link(ivUrl(i.id),'★ '+i.title)).join('')}</section>`;
}
function ivIssueFollowUp(issue,issues){
 const related=issues.filter(i=>i.id!==issue.id&&['historical','resolved'].includes(i.status)).map(i=>{
  const reasons=[];
  if(i.product_ids.some(id=>issue.product_ids.includes(id)))reasons.push('같은 품목');
  if(i.company_ids.some(id=>issue.company_ids.includes(id)))reasons.push('같은 기업');
  if(i.region_ids.some(id=>issue.region_ids.includes(id)))reasons.push('같은 지역');
  if(i.kind===issue.kind)reasons.push('같은 유형');
  return {i,reasons};
 }).filter(r=>r.reasons.length);
 return `<section class="iv-paper section-gap" id="iv-history"><h2>관련 과거 사례</h2>
 ${related.map(({i,reasons})=>`<article class="iv-brief">${ivBadge(i)} <small>${reasons.join(' · ')}</small><h3>${link(ivUrl(i.id),i.title)}</h3><p>${esc(i.summary)}</p></article>`).join('')||'<p>일치하는 과거 사례가 없습니다.</p>'}</section>`;
}
async function renderIssueDirectory(token){
 const d=await ivData();if(token!==generation)return;title('이슈·정책 조사','하나의 이슈에서 여러 원문과 시간 흐름, 관련 품목을 살펴보세요.');const p=query();
 $('view').innerHTML=`<div class="iv-anchor-nav">${link('/issues','이슈 묶음')}${link('/events?view=calendar','리스크 캘린더')}${link('/events?view=publications','공식 발표 원본')}</div>${ivFilters(d.catalog,p)}${d.issues.filter(i=>ivMatch(i,Object.fromEntries(p),d.catalog)).map(i=>ivIssueCard(i,d.catalog)).join('')||'<p class="iv-empty">필터를 넓혀 이슈를 찾아보세요.</p>'}`;ivFlowHeader(token);ivBindFilters('/issues');
}
function ivGeminiPanel(issue,token,host=document.querySelector('.iv-dossier-main'),mode='issue',subject=null){
 if(typeof publicRead!=='undefined'||!host)return;
 const ids=Array.isArray(issue)?issue:[issue.id],en=ivHomeEn();
 const panel=document.createElement('section');
 panel.className='iv-paper iv-ai';
 host.prepend(panel);
 const title=mode==='report'?(en?'Executive summary':'종합 요약'):(en?'Cause, impact and next steps':'원인과 영향 · 대응 방안');
 panel.innerHTML=`<h3>Gemini · ${title}</h3>`;
 if(!ids.length){
  panel.append(en?'No linked public issues available.':'연결된 공개 이슈가 없습니다.');
  return;
 }
 panel.innerHTML+=`<form><label>${en?'Optional question':'질문 (선택)'}<input maxlength="500"></label>
 <label><input type="checkbox" required> ${en?'Send public evidence and your question to Google. Free services may use inputs for training. Omit confidential and personal information.':'공개 근거와 질문을 Google에 보냅니다. 무료 서비스는 입력을 모델 개선에 사용할 수 있습니다. 기밀·개인정보를 입력하지 마세요.'}</label>
 <button class="primary">${en?'Analyze public issues':'공개 이슈 분석'} (${ids.length})</button></form><div role="status"></div>`;
 const box=panel.querySelector('[role=status]');
 panel.querySelector('form').onsubmit=async e=>{
  e.preventDefault();
  const button=e.target.querySelector('button');
  button.disabled=true;box.textContent=en?'Analyzing…':'분석 중…';
  try{
   const result=await mutate('/api/workspace/gemini',{issue_ids:ids,mode,subject,language:en?'en':'ko',question:e.target.querySelector('input').value.trim(),consent:true});
   if(token!==generation||!panel.isConnected)return;
   const warning=en?'AI inference · Verify sources':'AI 추론 · 원문 확인 필요';
   box.innerHTML=`<p class="iv-caption">${warning}</p>`+result.sections.map(s=>`<h3>${esc(s.heading)}</h3><p>${esc(s.text)}</p><small>${esc(s.issue)} · ${ivCites(s.sources)}</small>`).join('');
   const action=(label,fn)=>{
    const btn=document.createElement('button');btn.type='button';btn.textContent=label;box.append(btn);
    btn.onclick=async()=>{btn.disabled=true;try{await fn();btn.textContent=en?'Done':'완료';}catch(err){btn.disabled=false;notice(err.message,true);}};
   };
   action(en?'Save to report workspace':'보고서 자료함에 저장',()=>mutate(researchApi+'/items',{kind:'ai',entity_id:result.token}));
   if(mode==='report')action(en?'Insert into first included section':'첫 포함 섹션에 삽입',()=>{
    const area=document.querySelector('[name=report-section]:checked')?.closest('[data-report-section]').querySelector('textarea');
    if(!area)throw Error(en?'Select a section':'섹션을 선택하세요');
    area.value=title+' · '+warning+'\n'+result.sections.map(s=>s.heading+' · '+s.text+' '+s.sources[0].url).join('\n')+'\n\n'+area.value;
    area.dispatchEvent(new Event('input',{bubbles:true}));
   });
  }catch(err){box.textContent=en?'Analysis unavailable. Check the sources or retry later.':err.message;}
  finally{button.disabled=false;}
 };
}
async function renderIssueDetail(id,token){
 const d=await ivData();if(token!==generation)return;const issue=d.issues.find(i=>i.id===id);if(!issue)throw Error('이슈를 찾지 못했습니다.');const c=d.catalog,paths=ivPaths(c,issue),context={...(query().get('region')?{region:query().get('region')}:{})};ivContext={...context,issue:id,product:query().get('product')||issue.product_ids?.[0]||''};
 title('이슈 조사','기사·정책 원문과 조사 연결을 구분해 살펴보세요.');document.title=issue.title+' · KOTRA';
 $('view').innerHTML=`<nav class="iv-anchor-nav">${link('/issues','← 이슈 목록')}${link('/events?view=calendar','관련 일정')}${issue.product_ids.map(pid=>link(ivProduct(pid,{issue:id,...context}),ivProductName(c,pid))).join('')}</nav><header class="iv-dossier-heading"><div>${ivBadge(issue)}<p class="eyebrow">${esc(IV_KINDS[issue.kind]||'공식 자료 조사')}</p><h2>${esc(issue.title)}</h2><p>${esc(issue.summary)}</p></div><div class="actions"><button id="iv-watch-issue"></button><button data-iv-save="${esc(id)}">리포트에 담기</button><button class="primary" data-iv-brief="${esc(id)}">단독 리포트 만들기</button></div></header><div class="iv-dossier-layout"><div class="iv-dossier-main"><section class="iv-paper"><p class="eyebrow">원문에서 확인한 사실</p><h2>무슨 일이 있었나</h2>${issue.facts.map(f=>`<article class="iv-fact"><span class="iv-fact-mark">사실</span><div><p>${esc(f.text)}</p><small>${ivCites(f.sources)}</small></div></article>`).join('')}</section>${issue.documented_historical_impacts?.length?`<section class="iv-paper section-gap"><h2>원문에 기록된 당시 영향</h2>${issue.documented_historical_impacts.map(impact=>`<p>${esc(impact.text)}</p><small>${ivCites(impact.sources)}</small>`).join('')}</section>`:''}<section class="iv-paper section-gap"><div class="iv-section-head"><h2>이슈 타임라인</h2></div><ol class="iv-timeline">${issue.timeline.map(row=>`<li><time>${esc(row.date)}</time><div><span>${esc(row.kind||row.date_type||'발표')}</span><h3>${esc(row.title)}</h3>${ivCites(row.sources)}</div></li>`).join('')}</ol></section><section class="iv-paper section-gap"><div class="iv-section-head"><h2>원본 기사·공식 발표 [${issue.articles.length}]</h2><span class="iv-caption">기사·공식 발표</span></div>${issue.articles.map((article,i)=>`<article class="iv-article"><span>${String(i+1).padStart(2,'0')}</span><div><p class="iv-caption">${esc(article.publisher)}${article.published_at?' · '+esc(article.published_at):''}</p><h3>${source(article.url,article.title)}</h3></div></article>`).join('')}</section><section class="iv-paper section-gap"><h2>공급망에서 이어서 조사하기</h2><p class="iv-caption">아래 경로는 공식 기업 관계를 따라 찾은 조사 연결입니다. 과거 이슈의 실제 파급이나 현재 피해를 뜻하지 않습니다.</p>${ivIssueGraph(c,issue)}<div class="iv-path-list">${paths.slice(0,12).map(path=>`<div><button data-company="${esc(path.company_id)}">${esc(ivName(c,path.company_id))}</button><span>${path.hops?path.hops+'단계 조사 연결':'이슈 관련 기업'}</span>${path.edges.length?`<small>${path.edges.map(e=>esc(e.product||e.type_name)).join(' → ')}</small>`:''}${link('/supply-chain?'+new URLSearchParams({company:path.company_id,hops:2,direction:'both',issue:id}),'관계망 ↗')}</div>`).join('')}</div></section></div><aside class="iv-dossier-aside"><section class="iv-paper"><h3>사건 상태와 평가</h3><dl class="iv-definition"><dt>시간 구분</dt><dd>${esc(IV_STATUS[issue.status])}</dd><dt>대상별 위험등급</dt><dd>${ivIssueRisk(issue)?esc(d.risk_levels.find(l=>l.id===ivIssueRisk(issue)).name):'미평가'}</dd><dt>근거</dt><dd>공식 원문의 발표·기록</dd></dl><p class="iv-caption">${esc(issue.assessment.reason)}</p></section><section class="iv-paper section-gap"><h3>관련 지역·품목</h3><div class="iv-chips">${issue.region_ids.map(r=>link('/dashboard?region='+r,regions[r]||r)).join('')}${issue.product_ids.map(pid=>link(ivProduct(pid,{issue:id,...context}),ivProductName(c,pid))).join('')}</div></section><section class="iv-paper section-gap"><h3>다음 확인·대응</h3>${issue.actions.map(a=>`<p>${esc(a.text)}</p><small>${ivCites(a.sources)}</small>`).join('')}<p class="iv-caption">${esc(issue.scope_note)}</p></section><section class="iv-paper section-gap"><h3>관련 과거·정책 이슈</h3>${d.issues.filter(i=>i.id!==id&&(i.product_ids.some(p=>issue.product_ids.includes(p))||i.company_ids.some(cid=>issue.company_ids.includes(cid)))).map(i=>`<p>${ivBadge(i)}${link(ivUrl(i.id),i.title)}</p>`).join('')||link('/issues','다른 이슈 탐색 →')}</section></aside></div>`;
 ivFlowHeader(token);
 ivGeminiPanel(issue,token);
 ivWatchButton($('iv-watch-issue'),'iv-issues',id,'관심 이슈');
 const main=document.querySelector('.iv-dossier-main');
 const impacts=issue.documented_historical_impacts||[];
 const facts=main.querySelector('.iv-paper');
 const afterImpact=impacts.length?facts.nextElementSibling:facts;
 afterImpact.insertAdjacentHTML('afterend',`<section class="iv-paper section-gap iv-implications">
 <h2>공급망 영향</h2>
 <p>${esc(issue.scope_note)}</p>
 ${impacts.length?'':'<p class="iv-caption">현재 자료로는 개별 기업의 실제 피해를 확인할 수 없습니다.</p>'}
 <h3>한국 기업이 확인할 사항</h3>
 <p>${issue.product_ids.length?esc(issue.product_ids.map(pid=>ivProductName(c,pid)).join(' · '))+' 관련 거래가 있다면 ':''}계약 상대방과 적용 기간이 원문에 명시된 범위에 포함되는지 확인하세요.</p>
 <small>조사 제안 · 실제 영향이나 규제 적용 여부는 별도 확인이 필요합니다.</small></section>`);
 main.insertAdjacentHTML('beforeend',ivIssueFollowUp(issue,d.issues));
 $('view').querySelector('.iv-dossier-heading')?.insertAdjacentHTML('afterend',ivRiskBrief(issue));
 scBindCompanies($('view'));document.querySelectorAll('svg [data-company]').forEach(n=>n.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();scOpenCompany(n.dataset.company);}});ivBindIssueActions();
}
function ivBindIssueActions(){
 document.querySelectorAll('[data-iv-save]').forEach(b=>b.onclick=async()=>{const current=generation;await scSave('sc_issue',b.dataset.ivSave);ivHomeCount(current);});
 document.querySelectorAll('[data-iv-brief]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{const saved=await mutate(researchApi+'/items',{kind:'sc_issue',entity_id:b.dataset.ivBrief}),d=await ivData(),issue=d.issues.find(i=>i.id===b.dataset.ivBrief);const report=await mutate(researchApi+'/reports',{title:issue.title+' 조사 브리핑',report_type:'desk_briefing',item_ids:[saved.id]});navigate('/research?report='+report.id);}catch(e){notice(e.message,true);b.disabled=false;}});
}
function ivTariffPanel(product){
 const code=String(product.related_hs6||'');
 const hasCode=/^[0-9]{6}$/.test(code);
 const panel=document.createElement('section');
 panel.className='iv-tariff';
 const en=ivHomeEn();
 panel.innerHTML=`<div><h3>미국 관세 확인</h3><p>${hasCode?`<span>관련 통계 코드</span> <strong>HS ${code}</strong> <button type="button">코드 복사</button>`:en?'No related HS code on file.':'연결된 HS 코드가 없습니다.'}</p>
 <small>${en?'Reference only. Confirm classification, origin and entry date with official sources. No rate has been assigned.':'세율 미확정 · 통계 코드만으로 적용 세율을 판단하지 마세요. 품목 분류, 원산지와 수입 시점을 공식 자료에서 확인하세요.'}</small></div>
 <div>${source('https://hts.usitc.gov/',en?'USITC tariff schedule ↗':'USITC 관세표 ↗')}${source('https://rulings.cbp.gov/home',en?'CBP rulings ↗':'CBP 분류 판정 ↗')}</div>`;
 if(hasCode)panel.querySelector('button').onclick=async e=>{
  const button=e.currentTarget;
  try{await navigator.clipboard.writeText(code);button.textContent=ivHomeEn()?'Copied':'복사 완료';}
  catch{notice((ivHomeEn()?'Copy this code manually: ':'직접 복사하세요 · ')+code);}
 };
 return panel;
}
async function renderInvestigationProduct(token){
 const product=await renderProduct(token);if(token!==generation||!product)return;const d=await ivData();if(token!==generation)return;const id=query().get('product'),related=d.issues.filter(i=>i.product_ids.includes(id));ivContext={product:id,region:query().get('region')||'',issue:query().get('issue')||''};
 ivFlowHeader(token);
 const back=new URLSearchParams(query());back.delete('product');back.delete('issue');
 const actions=$('view').querySelector('.sc-quick-actions');
 actions.querySelector('a').href='/discovery?'+back;
 actions.querySelector('a').textContent='← 탐색 결과';
 $('sc-save-product').textContent='리포트에 담기';
 actions.insertAdjacentHTML('beforeend','<a class="button" href="/research">보고서 자료함 →</a>');
 const historical=related.filter(i=>['historical','resolved'].includes(i.status));
 const assessed=related.filter(i=>ivIssueRisk(i));
 const sources=new Set((product.source_links||[]).map(r=>r.url).filter(Boolean));
 const overview=document.createElement('section');
 overview.className='iv-overview';
 overview.innerHTML=`<div class="iv-section-head"><h2>리스크 요약</h2><span>${product.related_hs6?'관련 통계 HS '+esc(product.related_hs6):'통계 코드 미지정'}</span></div>
 <p>${assessed.length?'평가가 있는 관련 이슈 '+assessed.length+'건입니다. 각 이슈의 근거와 적용 범위를 확인하세요.':'현재 위험 수준을 판단할 평가 자료가 부족합니다.'}</p>
 <div class="iv-metrics">${[['관련 기업',product.companies.length],['공개 관계',product.relationships.length],['과거·종료 이슈',historical.length],['관계 원문',sources.size]].map(([name,n])=>`<div>${name}<strong>${n}</strong></div>`).join('')}</div>
 <p class="iv-caption">${esc(product.scope_note||'공개 관계만으로 개별 거래나 납품 여부를 확정할 수 없습니다.')}</p>`;
 actions.after(overview,ivTariffPanel(product));
 const ai=document.createElement('div');overview.after(ai);
 ivGeminiPanel(related.map(i=>i.id),token,ai,'product',id);
 if(product.trade?.history?.length){
  const en=ivHomeEn();
  overview.insertAdjacentHTML('beforeend',`<h3>${en?'Monthly US exports to the world':'미국의 월별 전 세계 수출'} · USD</h3>`+
   product.trade.history.map(h=>`<p>${esc(h.period)} · ${h.world_total?.toLocaleString()??'—'}</p>`).join(''));
 }
 const section=document.createElement('section');section.className='iv-product-context';section.innerHTML=`<div class="iv-section-head"><div><p class="eyebrow">POLICY · SUPPLY · KOREA</p><h2>이 품목에서 살펴볼 변화</h2></div><button class="primary" id="iv-product-brief">품목 리포트 만들기</button></div>${ivRiskBrief(related[0],id)}${related.map(i=>ivIssueCard(i,d.catalog,{product:id,...(ivContext.region?{region:ivContext.region}:{})})).join('')||`<div class="iv-paper"><p>해당 품목의 공식 기업·제품 원문에서 공급·수요 관계를 조사하세요.</p>${source('https://www.cbp.gov/trade','미국 통관·정책 원문')}</div>`}<div class="iv-investigation-steps"><a href="#iv-product-policy">정책·이슈</a><span>→</span><a href="#sc-product-chain">공급 기업</a><span>→</span><a href="#sc-product-trade">국가 흐름·한국 연결</a><span>→</span><a href="/research">근거·보고서</a></div>`;section.id='iv-product-policy';$('view').querySelector('.sc-product-nav').after(section);
 actions.append($('iv-product-brief'));
 $('iv-product-brief').onclick=async e=>{
  const button=e.currentTarget;
  button.disabled=true;
  try{
   const productItem=await mutate(researchApi+'/items',{kind:'sc_product',entity_id:id});
   const ids=[productItem.id];
   for(const issue of related.slice(0,49)){
    const saved=await mutate(researchApi+'/items',{kind:'sc_issue',entity_id:issue.id});
    ids.push(saved.id);
   }
   const title=ivProductName(d.catalog,id)+' 품목 리포트';
   const report=await mutate(researchApi+'/reports',{title,report_type:'desk_briefing',item_ids:ids});
   if(token===generation)navigate('/research?report='+report.id);
  }catch(error){notice(error.message,true);}
  finally{button.disabled=false;}
 };
 const korea=document.createElement('section');korea.className='iv-paper section-gap';korea.innerHTML=`<p class="eyebrow">KOREA CONNECTION</p><h2>한국 측 수입·기업 연결 조사</h2><p>위 국가 흐름의 한국 값은 미국 수출의 상대국 통계입니다. 한국의 전체 수입 의존도와는 범위가 다릅니다.</p><div class="iv-source-links">${source('https://tradedata.go.kr/cts/index.do','관세청 수출입무역통계')}${source('https://www.customs.go.kr/','관세청 품목분류·통관')}${source('https://dart.fss.or.kr/','DART 기업 공시')}</div>`;$('sc-product-trade').after(korea);
}
async function ivEnhanceCompany(dialog,company){
 const d=await ivData();if(!dialog.isConnected)return;const c=d.catalog,related=d.issues.filter(i=>i.company_ids.includes(company)||ivPaths(c,i).some(p=>p.company_id===company)),context={...ivContext};
 const direct=related.filter(i=>i.company_ids.includes(company));
 const history=direct.filter(i=>['historical','resolved'].includes(i.status));
 const entity=c.entities.find(n=>n.id===company),en=ivHomeEn();
 const active=direct.filter(i=>!history.includes(i));
 const focus=active[0]||history[0]||related[0];
 const path=focus&&ivPaths(c,focus).find(row=>row.company_id===company);
 const impact=focus?.documented_historical_impacts?.find(row=>row.target_id===company&&row.sources?.length);
 const bridge=path?.edges.map(edge=>{
  const name=id=>{const n=c.entities.find(x=>x.id===id);return (en&&n?.name_en)||n?.name||id;};
  return `<li>${esc(name(edge.from))} → ${esc(name(edge.to))} · ${esc(edge.product||edge.type_name)}
   <div>${ivCites(edge.evidence)}</div></li>`;
 }).join('');
 const conclusion=impact ? (en?'Historical impact':'과거 영향')+' · '+impact.text
  :bridge ? (en?'Check the product and contract dates along this path before assessing exposure.':'연결된 품목과 계약 기간을 먼저 대조하세요. 이 기업의 직접 피해는 추가 확인이 필요합니다.')
  :active.length
  ? (en?'Check the latest direct mention before assessing exposure. ':'직접 언급된 진행·예정 이슈의 원문을 먼저 확인하세요. ')+active[0].summary
  : history.length?(en?'Only past events mention this company directly. Current disruption is unconfirmed.':'직접 언급된 이슈는 모두 과거 사례입니다. 현재 공급 차질은 확인되지 않았습니다.')
  :(en?'No direct issue was found. Check the linked products and source documents.':'직접 언급된 이슈가 없습니다. 연결 품목과 거래 근거를 확인하세요.');
 const panel=document.createElement('section');
 panel.className='iv-company-glance';
 panel.innerHTML=`<div class="iv-section-head"><h3>이슈 연결</h3><button id="iv-watch-company"></button></div>
 <p class="iv-company-conclusion">${esc(conclusion)}</p>${bridge?`<ol class="iv-evidence-path">${bridge}</ol>`:''}
 ${ivRiskBrief(focus,company)}
 <button class="primary" id="iv-company-report">${en?'Create company briefing':'기업 브리핑 만들기'}</button>
 <p role="status" class="iv-caption" id="iv-brief-status"></p><div class="iv-company-links">${link('/map?q='+encodeURIComponent(entity?.name_en?.replace(/ (Corporation|Inc\.?|Company)$/i,'')||entity?.name||company),en?'Search EPA by name →':'EPA 시설명 검색 →')} ${link('/supply-chain?company='+encodeURIComponent(company),en?'Supply chain →':'공급망 분석 →')}</div>
 <div class="iv-metrics"><div>직접 언급<strong>${direct.length}</strong></div><div>직접 언급 중 과거·종료<strong>${history.length}</strong></div><div>관계로 연결<strong>${related.length-direct.length}</strong></div></div>
 ${[...active,...history,...related.filter(i=>!direct.includes(i))].slice(0,3).map(i=>`<div class="iv-brief">${ivBadge(i)} <small>${direct.includes(i)?'직접 언급':'간접 연결'}</small><h3>${link(ivUrl(i.id,{company}),i.title)}</h3></div>`).join('')}
 <small>기업 연결은 거래 차질이나 피해를 입증하지 않습니다.</small>`;
 dialog.querySelector('.sc25-profile-actions').after(panel);
 const ai=document.createElement('div');panel.after(ai);
 ivGeminiPanel(direct.map(i=>i.id),generation,ai,'company',company);
 dialog.querySelector('#iv-company-report').onclick=async event=>{
  const button=event.currentTarget;
  const status=dialog.querySelector('#iv-brief-status');
  button.disabled=true;
  status.textContent=en?'Saving evidence…':'자료 저장 중…';
  try{
   const sources=[['sc_company',company]];
   if(focus)sources.push(['sc_issue',focus.id]);
   for(const edge of path?.edges||[])sources.push(['sc_relationship',edge.id]);
   const ids=[];
   for(const [kind,entity_id] of sources){
    const item=await mutate(researchApi+'/items',{kind,entity_id});
    ids.push(item.id);
   }
   const title=en?(entity.name_en||entity.name)+' supply chain briefing':entity.name+' 공급망 브리핑';
   const report=await mutate(researchApi+'/reports',{title,report_type:'desk_briefing',item_ids:ids});
   if(!dialog.isConnected)return;
   dialog.querySelector('#sc-close').click();
   navigate('/research?report='+report.id);
  }catch(error){
   status.textContent=error.message;
   button.disabled=false;
  }
 };
 ivWatchButton(dialog.querySelector('#iv-watch-company'),'iv-companies',company,'관심 기업');
 dialog.querySelector('#sc-save-company').textContent='리포트에 담기';
 if(ivHomeEn())ivTranslateControls(dialog,true);
 const area=document.createElement('section');area.className='iv-company-context';area.innerHTML=`<p class="eyebrow">조사 맥락</p>${context.product?`<p>${link(ivProduct(context.product),ivProductName(c,context.product))}에서 이 기업의 역할을 살펴보고 있습니다.</p>`:''}<h3>관련 이슈와 조사 연결</h3>${related.map(i=>`<p>${ivBadge(i)}${link(ivUrl(i.id,{company,...(context.product?{product:context.product}:{})}),i.title)}</p>`).join('')||`<p>${source(company==='CO-MICRON'?'https://investors.micron.com/':'https://www.sec.gov/edgar/search/','기업 공시·사업 원문에서 조사')}</p>`}<p class="iv-caption">관련 사건·관계가 이 기업의 피해를 입증하지는 않습니다.</p>`;dialog.querySelector('#sc-tab-rel').prepend(area);
 const financials=document.createElement('div');financials.className='iv-financial-sources';financials.innerHTML=`<h3>재무·분기보고서 원문</h3><p class="iv-caption">회계기간·통화·연결 범위를 맞춰 매출·환율·물량 요인을 비교하세요.</p>${source('https://www.sec.gov/edgar/search/#/q='+encodeURIComponent(ivName(c,company)),'SEC 공시 검색')}`;dialog.querySelector('#sc-tab-sources').append(financials);
}

async function ivReviewCalendar(d,month,token){
 const en=ivHomeEn(),panel=document.createElement('section');
 panel.className='iv-paper section-gap';
 const history=d.issues.filter(i=>['historical','resolved'].includes(i.status));
 panel.innerHTML=`<h2>${en?'Historical follow-ups · separate from alerts':'과거 사례 후속 조치 · 경보와 별도'}</h2>`+
 history.map(i=>{
  const last=i.timeline.at(-1);
  const entities=i.company_ids.map(id=>link('/supply-chain?company='+encodeURIComponent(id),d.catalog.entities.find(n=>n.id===id)?.name_en||id));
  for(const id of i.product_ids)entities.push(link('/discovery?product='+encodeURIComponent(id),ivProductName(d.catalog,id)));
  return `<article class="iv-brief">${link(ivUrl(i.id,{}),i.title)} · ${entities.join(', ')}
  <p>${esc(last?.date||'')} ${esc(last?.title||'')} ${ivCites(last?.sources||[])}</p></article>`;
 }).join('');
 $('view').append(panel);
 try{
  const data=await get('/api/supply-chain/policy-review');
  if(generation!==token||!data.items.length)return;
  const rows=data.items.filter(r=>/semiconductor/i.test(r.title)&&[r.effective_on,r.publication_date].some(date=>date?.startsWith(month)));
  panel.insertAdjacentHTML('beforeend',`<h2>Federal Register · ${esc(month)}</h2>
   <p class="iv-caption">${en?'Semiconductor search results. Applicability unverified. Excluded from alerts.':'반도체 검색 결과입니다. 적용 여부 미확인 · 경보 제외'} · ${esc(data.retrieved_at.slice(0,10))}</p>
   ${rows.map(r=>`<article class="iv-brief">${source(r.html_url,r.title)}<p>${en?'Published':'공고'} ${esc(r.publication_date)} · ${en?'Effective':'발효'} ${esc(r.effective_on||'—')}</p></article>`).join('')||(en?'No matching dates.':'해당 월 자료 없음')}`);
 }catch{panel.append(en?'Policy feed unavailable':'정책 자료를 불러올 수 없습니다.');}
}
