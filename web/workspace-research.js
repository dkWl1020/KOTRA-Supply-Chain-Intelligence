'use strict';
const researchApi='/api/workspace/research';
async function mutate(url,data,method='POST'){
 const response=await fetch(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const result=await response.json();if(!response.ok)throw Error(result.error||'저장하지 못했습니다.');return result;
}
function notice(text,isError=false){
 let box=document.getElementById('notice');if(!box){box=document.createElement('div');box.id='notice';box.setAttribute('role','status');document.body.append(box);}
 box.className=isError?'toast toast-error':'toast';box.textContent=text;box.hidden=false;
 clearTimeout(notice.timer);notice.timer=setTimeout(()=>{box.hidden=true;},6000);
}
async function saveToResearch(item){
 const button=document.activeElement;
 try{if(button?.tagName==='BUTTON')button.disabled=true;
 const parsed=new URL(item.url,location.origin);const entity=decodeURIComponent(parsed.pathname.split('/')[2]||'');
 await mutate(researchApi+'/items',{kind:item.type,entity_id:entity});notice(ivHomeEn()?'Saved to report workspace.':'보고서 자료함에 저장했습니다.');ivHomeCount(generation);
 if(button?.tagName==='BUTTON')button.textContent='저장됨';
 }catch(e){notice(e.message,true);}finally{if(button?.tagName==='BUTTON')button.disabled=false;}
}
function researchKind(kind){return ({ai:'Gemini',sc_ecosystem:'산업 공급망',sc_network:'공급망 경로',sc_company:'기업',sc_relationship:'공급망 관계',sc_product:'품목',sc_issue:'이슈',company:'기업·조직',facility:'시설',issuer:'SEC 발행인',event:'사건',official_event:'사건',comparison:'지역 비교'})[kind]||kind;}
function researchItemUrl(item){if(item.kind==='sc_issue')return '/issues/'+encodeURIComponent(item.entity_id);if(item.kind==='sc_ecosystem'){const[industry,relation,as_of,filter]=item.entity_id.split('|');return '/supply-chain?'+new URLSearchParams({view:'ecosystem',industry:industry==='all'?'':industry,relation,as_of,hide_plans:filter==='hide_plans'?'1':'0'});}if(item.kind==='sc_network'){const[company,hops,direction,relation,as_of,filter]=item.entity_id.split('|');return '/supply-chain?'+new URLSearchParams({company,hops,direction,relation,...(as_of?{as_of}:{}),hide_plans:filter==='hide_plans'?'1':'0'});}if(item.kind==='sc_product')return '/discovery?product='+encodeURIComponent(item.entity_id);if(item.kind==='sc_company')return '/supply-chain?company='+encodeURIComponent(item.entity_id);if(item.kind==='sc_relationship')return '/supply-chain?edge='+encodeURIComponent(item.entity_id);if(item.kind==='comparison'){const[naics,metric,year,...selected]=item.entity_id.split('|');return '/industries?'+new URLSearchParams({naics,metric,year,regions:selected.join(',')});}return ({company:'/companies/',facility:'/facilities/',issuer:'/issuers/',event:'/events/',official_event:'/events/'})[item.kind]+encodeURIComponent(item.entity_id);}
function researchSources(item){
 try{
  const value=item.source_urls_json;
  const urls=Array.isArray(value)?value:JSON.parse(value);
  return Array.isArray(urls)?urls.filter(url=>typeof url==='string'):[];
 }catch{return [];}
}
function researchDetail(item){
 if(item.detail)return item.detail;
 const snap=item.snapshot||{},lines=[snap.summary||snap.profile?.overview||snap.role||snap.description];
 if(snap.related_hs6)lines.push('관련 통계 HS '+snap.related_hs6);
 const edges=item.kind==='sc_relationship'?[snap]:snap.relationships;
 if(Array.isArray(edges)){
  const names=new Map([...(snap.companies||[]),...(snap.nodes||[])].map(n=>[n.id,n.name]));
  const name=id=>names.get(id)||snap.company_names?.[id]||id;
  lines.push('저장된 관계 '+edges.length+'건');
  for(const e of edges.slice(0,3))lines.push([name(e.from)+' → '+name(e.to),e.type_name,e.product].filter(Boolean).join(' · '));
 }
 return [...lines,snap.scope_note].filter(Boolean).join('\n');
}
function researchDraft(doc){
 const charts=(doc.charts||[]).map((chart,i)=>({...chart,hidden:!document.querySelector('[name="report-chart"][value="'+i+'"]')?.checked}));
 const sections=[...document.querySelectorAll('[data-report-section]')].filter(row=>row.querySelector('[name="report-section"]').checked).map(row=>{
  const i=row.dataset.reportSection;
  return {heading:$('section-heading-'+i).value,text:$('section-text-'+i).value};
 });
 return {...doc,title:$('edit-title').value,sections,charts};
}
function researchExportMenu(id,doc){
 const dialog=document.createElement('dialog');
 dialog.className='iv-export';
 dialog.setAttribute('aria-labelledby','iv-export-title');
 dialog.innerHTML=`<form method="dialog">
 <div class="iv-section-head"><h2 id="iv-export-title">리포트 내보내기</h2><button value="cancel" aria-label="닫기">✕</button></div>
 <h3>${esc(ivHomeEn()?ivReportEnglish(doc.title):doc.title)}</h3><p>${ivHomeEn()?`Saved version · ${doc.sections.length} sections · ${doc.citations.length} sources`:`저장된 버전 · 본문 ${doc.sections.length}개 · 원문 ${doc.citations.length}개`}</p>
 <p class="iv-caption">섹션 및 차트 선택을 바꾼 경우 편집 화면에서 먼저 저장하세요.</p>
 <div class="iv-file-options">${[['docx','Word'],['html','HTML'],['json','JSON'],['pdf','PDF']].map(([v,name])=>`<label><input type="radio" name="format" value="${v}" ${v==='docx'?'checked':''}>${name}</label>`).join('')}</div>
 <p>PDF는 인쇄 창에서 ‘PDF로 저장’을 선택하세요.</p>
 <p role="status"></p><div class="actions"><button value="cancel">취소</button><button type="button" class="primary">내보내기</button></div></form>`;
 $('view').append(dialog);
 dialog.onclose=()=>dialog.remove();
 const button=dialog.querySelector('.primary');
 button.onclick=async()=>{
  const format=dialog.querySelector(':checked').value;
  button.disabled=true;
  try{
   if(format==='pdf'){
    dialog.close();
    const frame=document.createElement('iframe');
    frame.title='PDF 인쇄용 보고서';frame.className='iv-print-frame';
    frame.setAttribute('sandbox','allow-same-origin allow-modals');
    frame.onload=()=>{frame.contentWindow.print();setTimeout(()=>frame.remove(),60000);};
    frame.srcdoc=ivReportHtml(doc);document.body.append(frame);return;
   }
   if(format!=='json'&&!(ivHomeEn()&&format==='html')&&typeof publicExport==='function'){
    await publicExport(id,format);dialog.close();return;
   }
   let blob;
   if(format==='html'&&ivHomeEn())blob=new Blob([ivReportHtml(doc)],{type:'text/html;charset=utf-8'});
   else if(format==='json')blob=new Blob([JSON.stringify(doc,null,2)],{type:'application/json'});
   else{
    const response=await fetch(researchApi+'/reports/'+encodeURIComponent(id)+'/export?format='+format);
    if(!response.ok){const failure=await response.json().catch(()=>null);throw Error(failure?.error||'저장된 보고서를 내보내지 못했습니다.');}
    blob=await response.blob();
   }
   const url=URL.createObjectURL(blob),a=document.createElement('a');
   a.download='kotra_report.'+format;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
   dialog.close();
  }catch(error){dialog.querySelector('[role=status]').textContent=error.message;}
  finally{button.disabled=false;}
 };
 if(ivHomeEn())ivTranslateControls(dialog,true);
 dialog.showModal();
}
function researchDragSections(editor,update){
 let moving=null;
 for(const section of editor.querySelectorAll('[data-report-section]')){
  const handle=document.createElement('span');handle.draggable=true;handle.textContent='⠿ 순서 변경';handle.className='iv-drag';
  section.querySelector('.actions').prepend(handle);
  handle.ondragstart=e=>{moving=section;e.dataTransfer.setData('text/plain',section.dataset.reportSection);e.dataTransfer.effectAllowed='move';};
  handle.ondragend=()=>{moving=null;};
  section.ondragover=e=>{if(moving)e.preventDefault();};
  section.ondrop=e=>{
   if(!moving||section===moving)return;
   e.preventDefault();
   if(moving.compareDocumentPosition(section)&Node.DOCUMENT_POSITION_FOLLOWING)section.after(moving);
   else section.before(moving);
   moving=null;update();
  };
 }
}
function researchLivePreview(doc,id){
 const editor=$('report-editor'),layout=document.createElement('div');
 layout.className='iv-builder';
 editor.before(layout);
 layout.append(editor);
 layout.insertAdjacentHTML('afterbegin',`<aside class="iv-outline">
 <h2>보고서 구성</h2><div id="iv-outline-list"></div>
 <p class="iv-caption" id="iv-outline-meta"></p>
 <p class="iv-caption">${ivHomeEn()?'Section checkboxes control body text. Tables and citations stay attached.':'체크 표시는 본문 포함 여부입니다. 표와 출처는 그대로 유지됩니다.'}</p>
 </aside>`);
 layout.insertAdjacentHTML('beforeend',`<aside class="iv-sheet"><div class="iv-section-head"><h2>실시간 미리보기</h2><span id="iv-section-count"></span></div>
 <iframe title="편집 중인 보고서" sandbox=""></iframe>
 <p>${ivHomeEn()?'Save changes before exporting.':'내보내기 전에 변경 사항을 저장하세요.'}</p></aside>`);
 const frame=layout.querySelector('iframe'),outline=$('iv-outline-list');
 const state=document.createElement('span');state.className='iv-save-state';state.setAttribute('role','status');
 $('iv-export-open').after(state);
 const signature=d=>JSON.stringify([d.title,d.sections.map(s=>[s.heading,s.text]),d.charts.map(c=>!!c.hidden)]);
 const saved=signature(researchDraft(doc));
 function showState(draft){
  const dirty=saved!==signature(draft),en=ivHomeEn();
  state.textContent=dirty?(en?'Unsaved changes':'저장 전 변경 사항'):(en?'Saved':'저장됨');
  state.classList.toggle('dirty',dirty);
  return dirty;
 }
 $('iv-export-open').onclick=()=>{
  if(showState(researchDraft(doc))){
   notice(ivHomeEn()?'Save changes before exporting.':'변경 사항을 저장한 후 내보내세요.',true);
   editor.querySelector('button.primary').focus();
   return;
  }
  researchExportMenu(id,doc);
 };
 function update(){
  const draft=researchDraft(doc),en=ivHomeEn();
  showState(draft);
  $('iv-section-count').textContent=draft.sections.length+(en?' sections':'개 섹션');
  $('iv-outline-meta').textContent=en?`${doc.citations.length} sources · ${draft.charts.filter(c=>!c.hidden).length} charts`:`원문 ${doc.citations.length}개 · 차트 ${draft.charts.filter(c=>!c.hidden).length}개`;
  outline.replaceChildren();
  editor.querySelectorAll('[data-report-section]').forEach((row,index)=>{
   const i=row.dataset.reportSection,heading=$('section-heading-'+i);
   const included=row.querySelector('[name="report-section"]');
   const button=document.createElement('button');button.type='button';
   button.className=included.checked?'':'iv-muted';
   button.textContent=(index+1)+'. '+(heading.value||(en?'Untitled':'제목 없음'))+(included.checked?'':(en?' (excluded)':' (제외)'));
   button.onclick=()=>{row.scrollIntoView({block:'center'});heading.focus({preventScroll:true});};
   outline.append(button);
  });
  frame.srcdoc=ivReportHtml(draft);
 }
 researchDragSections(editor,update);
 let timer;
 editor.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{if(editor.isConnected)update();},180);});
 editor.addEventListener('click',e=>{if(e.target.closest('[data-section-up],[data-section-down]'))update();});
 editor.addEventListener('iv-language-change',update);
 update();
}
async function renderResearch(token){
 if(query().get('mode')==='analysis')return renderEvidenceAnalysis(token);
 title('보고서 자료함','저장한 기업·품목·이슈를 선택하고 메모를 더해 보고서를 만드세요.');
 const reportId=query().get('report');if(reportId)return renderReport(reportId,token);
 const [itemsResult,reportsResult]=await Promise.all([get(researchApi+'/items'),get(researchApi+'/reports').catch(()=>({rows:[],unavailable:true}))]);if(token!==generation)return;
 const trash=query().get('trash')==='1',items=itemsResult.rows.filter(i=>Boolean(i.deleted)===trash);
 let legacy=[];try{const value=JSON.parse(localStorage.getItem('kotra-research-v1')||'[]');if(Array.isArray(value))legacy=value;}catch{}
 $('view').innerHTML=`<div class="tabs"><a href="/research" ${!trash?'aria-current="page"':''}>저장 자료</a><a href="/research?mode=analysis">저장 근거 분석</a><a href="/research?trash=1" ${trash?'aria-current="page"':''}>휴지통</a></div>${legacy.length?`<section class="panel panel-pad section-gap"><h2>이 브라우저에 저장했던 자료</h2><p class="note">${legacy.length}개 항목을 서버 리서치로 가져올 수 있습니다. 기존 브라우저 자료는 그대로 보존합니다.</p><button id="migrate-research">기존 저장 자료 가져오기</button><p id="migration-result" role="status"></p></section>`:''}<div class="two-col section-gap"><section class="panel"><div class="panel-heading"><h2>${trash?'휴지통':'저장 자료'} <span class="muted">${items.length}</span></h2><button id="research-export" ${items.length?'':'disabled'}>목록 CSV</button></div>${items.map(i=>`<article class="event" data-item="${esc(i.id)}"><div class="actions">${!trash?`<input type="checkbox" name="report-item" value="${esc(i.id)}" checked aria-label="${esc(i.title)} 보고서에 포함">`:''}<span class="chip">${esc(researchKind(i.kind))}</span></div><h3>${i.kind==='ai'?esc(i.title):link(researchItemUrl(i),i.title)}</h3>
 <p class="iv-snapshot">${esc(researchDetail(i)||'저장된 상세 설명이 없습니다.')}</p>
 <div class="iv-source-links">${researchSources(i).slice(0,3).map((u,n)=>source(u,'원문 '+(n+1)+' ↗')).join('')}</div><details><summary>메모·태그와 원문</summary><div class="field section-gap"><label for="note-${i.id}">조사 메모</label><textarea id="note-${i.id}" maxlength="30000" rows="4">${esc(i.note)}</textarea></div><div class="field"><label for="tags-${i.id}">태그</label><input id="tags-${i.id}" maxlength="500" value="${esc(i.tags)}" placeholder="예: 반도체, 추가조사"></div><div class="source-row section-gap">${researchSources(i).map(u=>source(u)).join('')}</div><button class="item-save section-gap" data-id="${i.id}">메모 저장</button></details><button class="item-trash section-gap" data-id="${i.id}">${trash?'복구':'휴지통으로 이동'}</button></article>`).join('')||empty(trash?'휴지통이 비어 있습니다.':'기업·품목·이슈 상세 화면에서 보고서에 쓸 자료를 저장하세요.')}</section><div class="stack"><section class="panel panel-pad"><h2>리포트 빌더</h2><p role="status" id="iv-choice-total"></p><form id="create-report" class="stack"><div class="field"><label for="report-title">보고서 제목</label><input id="report-title" name="title" maxlength="200" required placeholder="예: 반도체 기업·시설 조사"></div><div class="field"><label for="report-type">보고서 종류</label><select id="report-type" name="report_type"><option value="desk_briefing">심층 조사 브리핑</option><option value="ews_monthly">EWS 관찰 보고서</option><option value="kakao_insight">핵심 인사이트</option></select></div><button class="primary" ${trash||!items.length?'disabled':''}>초안 만들기</button></form><p class="note">선택 자료의 원문·메모·근거 스냅샷을 고정합니다. 자동으로 사실·위험·거래를 확정하지 않습니다.</p></section><section class="panel"><div class="panel-heading"><h2>보고서</h2></div>${reportsResult.rows.map(r=>`<article class="event"><h3>${link('/research?report='+r.id,r.title)}</h3><span class="note">${esc(({desk_briefing:'심층 조사',ews_monthly:'EWS 관찰',kakao_insight:'핵심 인사이트'})[r.report_type])} · 버전 ${r.version}</span></article>`).join('')||empty(reportsResult.unavailable?'보고서 목록을 불러오지 못했습니다. 저장 자료를 눌러 다시 시도하세요.':'아직 작성한 보고서가 없습니다.')}</section></div></div>`;
 ivFlowHeader(token);
 const byId=Object.fromEntries(items.map(i=>[i.id,i]));
 const choices=[...document.querySelectorAll('[name="report-item"]')];
 function updateChoice(){
  const chosen=choices.filter(box=>box.checked).map(box=>byId[box.value]);
  const count=chosen.length;
  $('iv-choice-total').textContent=count+'개 선택 · 원문 '+new Set(chosen.flatMap(i=>researchSources(i))).size+'개'+(count>50?' · 최대 50개까지 선택하세요.':'');
  $('create-report').querySelector('button').disabled=!count||count>50;
  if(!$('report-title').dataset.edited)$('report-title').value=count?(chosen[0].title+(count>1?' 외 '+(count-1)+'건':'')+' 조사 보고서').slice(0,200):'';
 }
 $('report-title').oninput=()=>{$('report-title').dataset.edited='1';};
 choices.forEach(box=>box.onchange=updateChoice);
 updateChoice();
 $('research-export').onclick=()=>exportCsv('research',['title','kind','note','tags'],items);
 document.querySelectorAll('.item-save').forEach(b=>b.onclick=async()=>{const i=byId[b.dataset.id],note=$('note-'+i.id).value;try{const r=await mutate(researchApi+'/items/'+i.id,{version:i.version,note,tags:$('tags-'+i.id).value},'PATCH');i.version=r.version;i.note=note;notice('메모를 저장했습니다.');}catch(e){notice(e.message,true);}});
 document.querySelectorAll('.item-trash').forEach(b=>b.onclick=async()=>{const i=byId[b.dataset.id];try{await mutate(researchApi+'/items/'+i.id,{version:i.version,deleted:trash?0:1},'PATCH');await render();notice(trash?'자료를 복구했습니다.':'휴지통으로 이동했습니다.');}catch(e){notice(e.message,true);}});
 $('create-report').onsubmit=async e=>{e.preventDefault();const ids=[...document.querySelectorAll('[name="report-item"]:checked')].map(i=>i.value);if(ids.some(id=>$('note-'+id).value!==(byId[id].note||'')))return notice('변경한 메모를 먼저 저장하세요.',true);
 const submit=e.target.querySelector('button');submit.disabled=true;
 try{const r=await mutate(researchApi+'/reports',{title:$('report-title').value,report_type:$('report-type').value,item_ids:ids});navigate('/research?report='+r.id);}catch(err){notice(err.message,true);updateChoice();}};
 if($('migrate-research'))$('migrate-research').onclick=async e=>{e.target.disabled=true;let succeeded=0,failed=0;for(const item of legacy){try{const path=new URL(item.url,location.origin).pathname;const id=decodeURIComponent(path.split('/')[2]||'');const r=await mutate(researchApi+'/items',{kind:item.type,entity_id:id});if(!r.existing&&item.note)await mutate(researchApi+'/items/'+r.id,{version:1,note:String(item.note).slice(0,30000)},'PATCH');succeeded++;}catch{failed++;}}$('migration-result').textContent=`가져옴 ${succeeded} · 실패 ${failed}. 기존 브라우저 자료는 보존했습니다. 목록을 다시 열면 반영됩니다.`;};
}
async function renderReport(id,token){
 const r=await get(researchApi+'/reports/'+encodeURIComponent(id));if(token!==generation)return;const doc=r.document;
 title('보고서 편집',`저장된 근거 스냅샷 · 버전 ${r.version}`);
 $('view').innerHTML=link('/research','← 리서치 목록','back')+`<form id="report-editor" class="panel panel-pad"><div class="field"><label for="edit-title">제목</label><input id="edit-title" maxlength="200" required value="${esc(doc.title)}"></div><div class="actions section-gap"><button class="primary">변경 저장</button><button type="button" id="iv-export-open">리포트 내보내기 ↓</button></div><p class="note">편집 후 저장한 버전을 내보냅니다. 다운로드에는 원문 링크와 자료 한계가 함께 포함됩니다.</p><fieldset class="section-gap"><legend>보고서에 포함할 시각화</legend>${(doc.charts||[]).map((c,i)=>`<label class="sc-scrap-choice"><input type="checkbox" name="report-chart" value="${i}" ${c.hidden?'':'checked'}>${esc(c.heading)}</label>`).join('')||'<p class="note">선택 자료에 저장된 차트가 없습니다.</p>'}</fieldset><div class="stack">${doc.sections.map((s,i)=>`<section class="section-gap" data-report-section="${i}"><div class="actions"><label><input type="checkbox" name="report-section" checked> 포함</label><button type="button" data-section-up>위로 ↑</button><button type="button" data-section-down>아래로 ↓</button></div><div class="field"><label for="section-heading-${i}">섹션 제목 ${i+1}</label><input id="section-heading-${i}" maxlength="200" value="${esc(s.heading)}"></div><div class="field"><label for="section-text-${i}">본문 ${i+1}</label><textarea id="section-text-${i}" rows="8" maxlength="100000">${esc(s.text)}</textarea></div></section>`).join('')}</div></form><section class="panel panel-pad section-gap"><h2>고정된 원문 근거</h2>${doc.citations.map(c=>`<p>${source(c.url,c.title+' ↗')}</p>`).join('')||'<p class="note">원문 링크가 없는 자료가 포함되어 있습니다.</p>'}<h3>자료 해석</h3>${doc.limitations.map(t=>`<p class="note">${esc(t)}</p>`).join('')}</section>`;
 document.querySelectorAll('[data-section-up],[data-section-down]').forEach(b=>b.onclick=()=>{const row=b.closest('[data-report-section]');if(b.hasAttribute('data-section-up')&&row.previousElementSibling)row.previousElementSibling.before(row);else if(b.hasAttribute('data-section-down')&&row.nextElementSibling)row.nextElementSibling.after(row);});
 ivFlowHeader(token);
 researchLivePreview(doc,id);
 const ai=document.createElement('div');$('report-editor').before(ai);
 const snapshots=doc.source_snapshots||[];
 const ids=snapshots.flatMap(s=>s.facts&&s.id?[s.id]:s.model&&s.issue_ids||[]);
 if(!ids.length&&(typeof publicRead==='undefined'||document.querySelector('meta[name=hosted-ai]'))){
  try{
   const {issues}=await ivData();
   if(token!==generation)return;
   for(const issue of issues){
    if(snapshots.some(s=>issue.company_ids.includes(s.id)||issue.product_ids.includes(s.product_id)))ids.push(issue.id);
   }
  }catch{/* The report remains editable offline. */}
  if(token!==generation)return;
 }
 ivGeminiPanel([...new Set(ids)],token,ai,'report');
 $('report-editor').onsubmit=async e=>{
  e.preventDefault();
  const draft=researchDraft(doc);
  if(!draft.sections.length)return notice('섹션을 하나 이상 선택하세요.',true);
  try{
   await mutate(researchApi+'/reports/'+id,{version:r.version,title:draft.title,chart_indices:draft.charts.flatMap((c,i)=>c.hidden?[]:[i]),sections:draft.sections},'PATCH');
   await render();notice('새 버전으로 저장했습니다.');
  }catch(err){notice(err.message,true);}
 };
}
