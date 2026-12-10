'use strict';
// Personal investigation state. Questions never enter navigation URLs or the public dataset.
const CASE_KEY='kotra-investigation-context-v1',CASE_BASKET_KEY='kotra-investigation-basket-v1';
const caseEmpty=()=>({issue:'',company:'',product:'',question:'',drafts:{},aiDrafts:{}});
let caseCatalog=null;
function caseValidateState(value){
 if(!value||typeof value!=='object'||Array.isArray(value))throw Error('조사 맥락 형식 오류');
 const state=caseEmpty();
 for(const [key,prefix]of[['issue','ISS'],['company','CO'],['product','PRD']]){const id=value[key]||'';if(typeof id!=='string'||id&&!new RegExp('^'+prefix+'-[A-Z0-9-]{1,100}$').test(id))throw Error('조사 대상 형식 오류');state[key]=id;}
 if(typeof(value.question??'')!=='string'||(value.question||'').length>1000)throw Error('조사 질문은 1000자 이하여야 합니다.');state.question=value.question||'';
 for(const [key,max]of[['drafts',1000],['aiDrafts',2000]]){const rows=value[key]||{};if(typeof rows!=='object'||Array.isArray(rows)||Object.keys(rows).length>500)throw Error('조사 질문 기록 형식 오류');
  for(const [id,text]of Object.entries(rows)){if(!/^[A-Z0-9_|-]{1,310}$/.test(id)||typeof text!=='string'||text.length>max)throw Error('조사 질문 기록 형식 오류');if(text)state[key][id]=text;}}
 return state;
}
function caseValidateBasket(value){
 if(!value||!Array.isArray(value.ids)||!Array.isArray(value.excluded)||value.ids.length>50||value.excluded.length>50||[...value.ids,...value.excluded].some(id=>!(/^[a-f0-9]{32}$/).test(id)))throw Error('조사 바구니 형식 오류');
 const ids=[...new Set(value.ids)],contexts={};
 for(const id of ids){const row=value.contexts?.[id];if(row){const c=caseValidateState(row);contexts[id]={issue:c.issue,company:c.company,product:c.product};}}
 return {ids,excluded:[...new Set(value.excluded)].filter(id=>ids.includes(id)),contexts};
}
function caseRead(key,empty,validate){try{const raw=localStorage.getItem(key);return raw?validate(JSON.parse(raw)):empty();}catch{return empty();}}
const caseState=()=>caseRead(CASE_KEY,caseEmpty,caseValidateState);
const caseBasket=()=>caseRead(CASE_BASKET_KEY,()=>({ids:[],excluded:[],contexts:{}}),caseValidateBasket);
function caseWrite(key,value){try{localStorage.setItem(key,JSON.stringify(value));}catch{throw Error('저장 공간이 부족합니다. 리서치에서 개인 조사 백업을 먼저 내려받으세요.');}}
function caseSetQuestion(text){const state=caseState();state.question=text;state.drafts[state.issue||'_']=text;caseWrite(CASE_KEY,caseValidateState(state));}
function caseSelectIssue(state,issue,params){
 const next=structuredClone(state);if(next.issue!==issue.id){next.drafts[next.issue||'_']=next.question;next.question=next.drafts[issue.id]||(!next.issue?next.question:'');next.company='';next.product='';}
 next.issue=issue.id;if(params.company)next.company=params.company;if(params.product)next.product=params.product;return caseValidateState(next);
}
function caseUrl(path,state=caseState()){
 const url=new URL(path,'https://case.invalid');if(state.issue)url.searchParams.set('issue',state.issue);if(state.product)url.searchParams.set('product',state.product);if(state.company)url.searchParams.set('company',state.company);
 return url.pathname+(url.searchParams.size?'?'+url.searchParams:'');
}
function caseIssueUrl(state=caseState(),tab=''){return state.issue?caseUrl('/issues/'+encodeURIComponent(state.issue)+(tab?'?tab='+tab:''),state):'/issues';}
function caseSupplyUrl(state=caseState()){const company=state.company||caseCatalog?.issues.find(i=>i.id===state.issue)?.company_ids[0]||'';return caseUrl('/supply-chain?hops=1&direction=both',{...state,company});}
function caseRemember(id){
 if(!/^[a-f0-9]{32}$/.test(id||''))throw Error('저장된 자료 ID를 확인할 수 없습니다.');const basket=caseBasket();if(!basket.ids.includes(id)){if(basket.ids.length>=50)throw Error('바구니는 50개까지 담을 수 있습니다. 기존 자료는 리서치에 보관돼 있습니다.');basket.ids.push(id);}
 const {issue,company,product}=caseState();basket.contexts[id]={issue,company,product};basket.excluded=basket.excluded.filter(v=>v!==id);caseWrite(CASE_BASKET_KEY,basket);caseRefreshBadge();
}
function caseRefreshBadge(){const button=document.getElementById('case-basket-open');if(button)button.textContent='조사 바구니'+(caseBasket().ids.length?' · '+caseBasket().ids.length:'');}
function caseRelevantEdges(catalog,state,issue){
 const edges=state.product?catalog.relationships.filter(e=>e.product_id===state.product):issue?[...new Map(ivPaths(catalog,issue,2).flatMap(p=>p.edges).map(e=>[e.id,e])).values()]:catalog.relationships.filter(e=>e.from===state.company||e.to===state.company);
 return new Set(edges.map(e=>e.id));
}
function caseSnapshot(item){if(item.snapshot&&typeof item.snapshot==='object')return item.snapshot;try{return JSON.parse(item.snapshot_json)||{};}catch{return {};}}
function caseItemUrl(item,bound){
 const url=new URL(researchItemUrl(item),'https://case.invalid');if(item.kind==='sc_relationship'&&caseSnapshot(item).from)url.searchParams.set('company',caseSnapshot(item).from);
 if(bound?.issue&&!url.pathname.startsWith('/issues/'))url.searchParams.set('issue',bound.issue);if(bound?.product&&!url.searchParams.has('product'))url.searchParams.set('product',bound.product);
 return url.pathname+url.search;
}
function caseReportSections(state,items,tasks,data,includeTasks){
 const selected=items.filter(i=>['sc_issue','sc_risk'].includes(i.kind)).map(caseSnapshot),issues=[...new Set(selected.map(s=>s.issue_id||s.id))].map(id=>data.issues.find(i=>i.id===id)).filter(Boolean),companyIds=[...new Set([...(state.company?[state.company]:[]),...issues.flatMap(i=>i.company_ids),...items.filter(i=>i.kind==='sc_company').map(i=>caseSnapshot(i).id)].filter(Boolean))];
 const sections=[{heading:'핵심 리스크',text:issues.map(i=>(IV_STATUS[i.status]||i.status)+' · '+ivIssueSummary(i)).join('\n')||items.map(i=>i.title).join('\n')},{heading:'관련 기업',text:companyIds.map(id=>ivName(data.catalog,id)).join(' · ')||'기업 미지정'},{heading:'우선 대응',text:issues.flatMap(i=>i.actions.slice(0,3).map(a=>(RISK_ACTION_LABELS[a.action_type]||'조사 권고')+' · '+riskActionTitle(a))).join('\n')||'선택 자료의 기업·품목별 조건 검토'}];
 if(state.question)sections.push({heading:'조사 질문',text:state.question});
 if(includeTasks){const issues=new Set(items.filter(i=>['sc_issue','sc_risk'].includes(i.kind)).map(i=>caseSnapshot(i).issue_id||caseSnapshot(i).id||i.entity_id.split('|')[0]));const rows=Object.values(tasks).filter(t=>issues.has(t.issue_id));
  if(rows.length)sections.push({heading:'내 대응 기록 · 개인 조사 메모',text:rows.map(t=>{const issue=data.issues.find(i=>i.id===t.issue_id),action=issue?.actions.find(a=>a.id===t.action_id);return [issue?'이슈: '+issue.title:'',(action?.text||t.action_id),'상태: '+(RISK_TASK_STATES[t.status]||'확인 전'),t.owner?'담당: '+t.owner:'',t.due?'내 확인 기한: '+t.due:'',t.note||''].filter(Boolean).join('\n');}).join('\n\n')});}
 return sections;
}
function caseBackupMergePlan(value){
 const incoming=value.investigation_context?caseValidateState(value.investigation_context):caseEmpty(),current=caseState(),a=caseBasket(),b=value.investigation_basket?caseValidateBasket(value.investigation_basket):{ids:[],excluded:[],contexts:{}};
 const ids=[...new Set([...a.ids,...b.ids])];if(ids.length>50)throw Error('병합할 바구니가 50개를 넘습니다. 현재 자료를 정리한 뒤 가져오세요.');
 return {state:current.issue||current.question||current.company||current.product?current:incoming,basket:caseValidateBasket({ids,excluded:a.excluded,contexts:{...b.contexts,...a.contexts}})};
}
function caseApplyBackup(plan){
 const previous=localStorage.getItem(CASE_KEY);caseWrite(CASE_KEY,plan.state);
 try{caseWrite(CASE_BASKET_KEY,plan.basket);}catch(error){if(localStorage.getItem(CASE_KEY)===JSON.stringify(plan.state)){if(previous===null)localStorage.removeItem(CASE_KEY);else localStorage.setItem(CASE_KEY,previous);}throw error;}
}
async function caseOpenBasket(){
 try{
  document.getElementById('case-basket')?.remove();const [result,data]=await Promise.all([get(researchApi+'/items'),ivData()]);const basket=caseBasket(),byId=Object.fromEntries(result.rows.filter(i=>!i.deleted).map(i=>[i.id,i])),state=caseState(),dialog=document.createElement('dialog');dialog.id='case-basket';dialog.className='case-basket';dialog.setAttribute('aria-labelledby','case-basket-title');
  dialog.innerHTML=`<header><div><span class="eyebrow">내 조사 근거</span><h2 id="case-basket-title">조사 바구니</h2></div><button type="button" data-case-close aria-label="조사 바구니 닫기">닫기</button></header><p class="case-question">${esc(state.question||'필요한 근거를 모아 조사 질문에 답해보세요.')}</p><p class="iv-caption">선택한 자료만 보고서에 포함합니다. 바구니에서 빼도 리서치의 원본은 보존됩니다.</p><div class="case-basket-items">${basket.ids.map(id=>{const row=byId[id],bound=basket.contexts[id],issue=data.issues.find(i=>i.id===bound?.issue);return `<article><label><input type="checkbox" data-case-include="${esc(id)}" ${basket.excluded.includes(id)||!row?'':'checked'} ${row?'':'disabled'} aria-label="${esc(row?.title||'사용할 수 없는 자료')} 보고서에 포함"><span class="chip">${esc(row?researchKind(row.kind):'자료 없음')}</span></label>${row?`<h3><button data-case-item="${esc(id)}">${esc(row.title)}</button></h3>`:'<p>삭제되었거나 이 브라우저에 없는 자료입니다.</p>'}${issue?`<small>${esc(issue.title)}</small>`:''}<button class="case-remove" data-case-remove="${esc(id)}">바구니에서 빼기</button></article>`;}).join('')||'<div class="case-empty"><h3>이슈에서 조사를 시작하세요</h3><p>이슈·기업·공급망에서 ‘바구니에 담기’를 눌러 근거를 모을 수 있습니다.</p><button data-case-start>이슈 살펴보기</button></div>'}</div><form id="case-report-form"><label for="case-report-title">보고서 제목</label><input id="case-report-title" required maxlength="200" value="${esc((state.question||data.issues.find(i=>i.id===state.issue)?.title||'공급망 조사').slice(0,150)+' · 브리핑')}"><label class="case-check"><input id="case-include-tasks" type="checkbox" checked>선택한 이슈의 내 대응 기록 포함</label><button class="primary" ${basket.ids.some(id=>byId[id]&&!basket.excluded.includes(id))?'':'disabled'}>선택 근거로 보고서 만들기</button><p class="case-report-status" role="status"></p></form><footer><button data-case-research>리서치에서 메모·백업 관리</button><small>개인 기록은 이 브라우저에 저장됩니다.</small></footer>`;
  document.body.append(dialog);dialog.showModal();const close=()=>{dialog.close();dialog.remove();};dialog.querySelector('[data-case-close]').onclick=close;dialog.addEventListener('cancel',e=>{e.preventDefault();close();});
  dialog.querySelectorAll('[data-case-item]').forEach(b=>b.onclick=()=>{const row=byId[b.dataset.caseItem];close();navigate(caseItemUrl(row,basket.contexts[row.id]));});
  dialog.querySelectorAll('[data-case-remove]').forEach(b=>b.onclick=()=>{const next=caseBasket(),id=b.dataset.caseRemove;next.ids=next.ids.filter(v=>v!==id);next.excluded=next.excluded.filter(v=>v!==id);delete next.contexts[id];try{caseWrite(CASE_BASKET_KEY,next);close();caseRefreshBadge();caseOpenBasket();}catch(e){notice(e.message,true);}});
  dialog.querySelectorAll('[data-case-include]').forEach(box=>box.onchange=()=>{try{const next=caseBasket();next.excluded=box.checked?next.excluded.filter(v=>v!==box.dataset.caseInclude):[...new Set([...next.excluded,box.dataset.caseInclude])];caseWrite(CASE_BASKET_KEY,next);dialog.querySelector('[type="submit"],.primary').disabled=![...dialog.querySelectorAll('[data-case-include]:checked')].length;}catch(e){box.checked=!box.checked;notice(e.message,true);}});
  const openResearch=()=>{close();navigate('/research');};dialog.querySelector('[data-case-research]').onclick=openResearch;dialog.querySelector('[data-case-start]')?.addEventListener('click',()=>{close();navigate('/issues');});
  dialog.querySelector('form').onsubmit=async e=>{e.preventDefault();const button=e.target.querySelector('.primary'),status=dialog.querySelector('.case-report-status');button.disabled=true;let createdId='';try{const ids=[...dialog.querySelectorAll('[data-case-include]:checked')].map(b=>b.dataset.caseInclude).filter(id=>byId[id]);if(!ids.length)throw Error('보고서에 넣을 근거를 선택하세요.');const created=await mutate(researchApi+'/reports',{title:dialog.querySelector('#case-report-title').value,report_type:'desk_briefing',item_ids:ids});createdId=created.id;const report=await get(researchApi+'/reports/'+created.id),extra=caseReportSections(caseState(),ids.map(id=>byId[id]),riskTasks(),data,dialog.querySelector('#case-include-tasks').checked);await mutate(researchApi+'/reports/'+created.id,{version:report.version,title:report.document.title,sections:[...extra,...report.document.sections.filter(s=>!['핵심 리스크','관련 기업','우선 대응'].includes(s.heading))]},'PATCH');close();navigate('/research?report='+created.id);}catch(error){status.textContent=error.message+(createdId?' 기본 초안은 리서치에 보존돼 있습니다.':'');button.disabled=false;}};
 }catch(e){notice(e.message,true);}
}
function caseRenderBar(data){
 document.getElementById('case-context')?.remove();const state=caseState(),issue=data.issues.find(i=>i.id===state.issue),bar=document.createElement('section');bar.id='case-context';bar.className='case-context';bar.setAttribute('aria-label','현재 조사 맥락');
 bar.innerHTML=`<div class="case-context-main"><span class="case-label">현재 조사</span><p>${esc(state.question||issue?.title||'대상 미선택')}</p><details><summary>${state.question?'질문 수정':'조사 질문 정하기'}</summary><form><label for="case-question-input">계속 확인할 조사 질문</label><input id="case-question-input" maxlength="1000" value="${esc(state.question)}" placeholder="예: 이 정책에서 우리 거래가 먼저 확인할 조건은?"><button>질문 저장</button></form></details></div><div class="case-context-tags">${issue&&state.question?link(caseIssueUrl(),issue.title):''}${state.company?`<span>${esc(ivName(data.catalog,state.company))}</span>`:''}${state.product?`<span>${esc(ivProductName(data.catalog,state.product))}</span>`:''}${issue||state.question||state.company||state.product?'<button data-case-reset>맥락 초기화</button>':''}</div><nav aria-label="조사 진행"><a data-case-step="1" href="${caseIssueUrl()}">1 변화·근거 확인</a><span>→</span><a data-case-step="2" href="${caseSupplyUrl()}">2 공급망 조사</a><span>→</span><a data-case-step="3" href="${caseIssueUrl(state,'actions')}">3 대응 정리</a><button data-case-basket>바구니에서 보고서로 ↗</button></nav>`;
 const heading=document.querySelector('.page-heading');if(heading)heading.after(bar);else $('view').before(bar);
 bar.querySelector('form').onsubmit=e=>{e.preventDefault();try{caseSetQuestion(bar.querySelector('input').value.trim());caseRenderBar(data);notice('조사 질문을 이 브라우저에 저장했습니다.');}catch(err){notice(err.message,true);}};
 bar.querySelector('[data-case-reset]')?.addEventListener('click',()=>{try{const old=caseState();caseWrite(CASE_KEY,{...caseEmpty(),drafts:old.drafts,aiDrafts:old.aiDrafts});caseRenderBar(data);document.querySelectorAll('#sc-network .case-unrelated').forEach(el=>el.classList.remove('case-unrelated'));document.querySelector('.case-network-focus')?.remove();notice('현재 선택을 해제했습니다. 바구니와 기존 메모는 유지됩니다.');}catch(e){notice(e.message,true);}});bar.querySelector('[data-case-basket]').onclick=caseOpenBasket;const path=location.pathname,step=path==='/supply-chain'?'2':path.startsWith('/issues/')?(query().get('tab')==='actions'?'3':'1'):'';bar.querySelectorAll('[data-case-step]').forEach(a=>{if(a.dataset.caseStep===step)a.setAttribute('aria-current','step');});
 const supply=document.querySelector('[data-nav="supply-chain"]');if(supply)supply.setAttribute('href',caseSupplyUrl());if(typeof layoutCompactContext==='function')layoutCompactContext();
}
async function caseCompany(dialog,id){
 caseCatalog=caseCatalog||await ivData();if(!dialog.isConnected)return;dialog.querySelector('.case-company-context')?.remove();
 const state={...caseState(),company:id},row=document.createElement('nav');row.className='case-company-context';
 row.innerHTML=state.issue?link(caseIssueUrl(state),'선택 이슈로 돌아가기')+link(caseIssueUrl(state,'actions'),'기업별 대응'):link('/issues','관련 이슈 조사');
 const related=caseCatalog.issues.map(issue=>({issue,direct:issue.company_ids.includes(id),path:ivPaths(caseCatalog.catalog,issue).find(p=>p.company_id===id)})).filter(item=>item.direct||item.path);
 dialog.querySelector('.case-company-risks')?.remove();
 if(related.length){const links=document.createElement('section');links.className='case-company-risks';links.innerHTML='<h3>리스크·대응</h3>'+related.map(({issue,direct,path})=>'<article><span>'+esc(direct?'기업 관련':'공급망 '+path.hops+'단계 연결')+' · '+esc(IV_STATUS[issue.status])+'</span>'+link(caseIssueUrl({...state,issue:issue.id}),issue.title)+link(caseIssueUrl({...state,issue:issue.id},'actions'),'대응 검토 →')+'</article>').join('')+'';dialog.querySelector('.sc25-profile-actions')?.after(links);}
 dialog.querySelector('.case-company-common')?.remove();
 const entity=caseCatalog.catalog.entities.find(n=>n.id===id),common=caseCatalog.issues.filter(i=>ivCurrent(i)&&i.scope_type==='national_policy_context'&&!i.company_ids.length&&i.industry_ids.some(tag=>entity?.industries.includes(tag)));
 if(common.length){const block=document.createElement('details');block.className='case-company-common';block.innerHTML='<summary>업종 공통 점검</summary>'+common.map(i=>'<article>'+link(caseIssueUrl({...state,issue:i.id,product:''},'actions'),i.title)+'</article>').join('');dialog.querySelector('.sc25-profile-actions')?.after(block);}
 dialog.querySelector('.sc25-profile-actions')?.after(row);const network=dialog.querySelector('.sc25-profile-actions a.primary');if(network)network.setAttribute('href',caseSupplyUrl(state));
}

async function caseAfterRender(token,route){
 const data=await ivData();if(token!==generation)return;caseCatalog=data;let state=caseState();const p=query(),id=route.startsWith('/issues/')?decodeURIComponent(route.split('/')[2]):p.get('issue'),issue=data.issues.find(i=>i.id===id),company=route.startsWith('/companies/CO-')?decodeURIComponent(route.split('/')[2]):p.get('company'),product=p.get('product');
 if(issue)state=caseSelectIssue(state,issue,{company:data.catalog.entities.some(n=>n.id===company)?company:'',product:data.catalog.products.some(n=>n.product_id===product)?product:''});
 else{if(data.catalog.entities.some(n=>n.id===company))state.company=company;if(data.catalog.products.some(n=>n.product_id===product))state.product=product;}
 try{caseWrite(CASE_KEY,state);}catch(e){notice(e.message,true);}caseRenderBar(data);const companyDialog=document.getElementById('sc-company-dialog');if(companyDialog?.dataset.companyId)await caseCompany(companyDialog,companyDialog.dataset.companyId);
 let basketButton=document.getElementById('case-basket-open');if(!basketButton){basketButton=document.createElement('button');basketButton.id='case-basket-open';basketButton.type='button';document.querySelector('.topbar').append(basketButton);basketButton.onclick=caseOpenBasket;}caseRefreshBadge();
 if(route==='/research'){$('view').insertAdjacentHTML('afterbegin','<div class="case-research-entry"><button data-case-research-basket>조사 바구니 열기</button><span>모은 근거를 선택해 질문·대응 기록과 함께 보고서로 만드세요.</span></div>');$('view').querySelector('[data-case-research-basket]').onclick=caseOpenBasket;}
 const panel=document.querySelector('.risk-analysis');if(panel){const key=[state.issue,state.company,state.product].join('|'),field=panel.querySelector('#risk-ai-question');if(field){field.value=state.aiDrafts[key]||state.question;field.addEventListener('input',()=>{try{const next=caseState();next.aiDrafts[key]=field.value;caseWrite(CASE_KEY,caseValidateState(next));}catch(e){notice(e.message,true);}});}
  const controls=document.createElement('nav');controls.className='case-next-actions';controls.innerHTML=link(caseSupplyUrl(),'공급망에서 연결 조사 →')+'<button data-case-add-risk>대응 근거를 바구니에 담기</button>';panel.querySelector('.risk-tabs').before(controls);controls.querySelector('button').onclick=()=>scSave('sc_risk',[state.issue,state.company,state.product].join('|'));}
 if(route==='/supply-chain'&&(state.issue||state.product)){const svg=document.getElementById('sc-network');if(svg){const edges=caseRelevantEdges(data.catalog,state,data.issues.find(i=>i.id===state.issue)),nodes=new Set(data.catalog.relationships.filter(e=>edges.has(e.id)).flatMap(e=>[e.from,e.to])),tools=document.createElement('div');if(![...svg.querySelectorAll('[data-edge]')].some(el=>edges.has(el.dataset.edge)))return;tools.className='case-network-focus';tools.innerHTML='<label><input type="checkbox" checked>선택 품목·이슈의 조사 경로 강조</label>'+link(caseIssueUrl(state,'actions'),'대응으로 이어가기 →');svg.parentElement.before(tools);const apply=()=>{const on=tools.querySelector('input').checked;svg.querySelectorAll('[data-edge]').forEach(el=>el.classList.toggle('case-unrelated',on&&!edges.has(el.dataset.edge)));svg.querySelectorAll('[data-node]').forEach(el=>el.classList.toggle('case-unrelated',on&&!nodes.has(el.dataset.node)));};tools.querySelector('input').onchange=apply;apply();}}
}
