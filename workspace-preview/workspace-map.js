'use strict';
let workspaceMap=null;
function disposeMap(){if(workspaceMap){workspaceMap.remove();workspaceMap=null;}}
async function loadCoreMap(){
 const [data,companies,sources]=await Promise.all([get('/api/map'),get('/api/data/companies?limit=100').catch(()=>({rows:[]})),get('/api/data/sources?limit=100').catch(()=>({rows:[]}))]);
 return data.facilities.map(f=>{
  const company=companies.rows.find(c=>c.company_id===f.operator_company_id);
  const ref=sources.rows.find(s=>s.source_id===f.coordinate_source);
  return {...f,registry_id:f.facility_id,name:f.facility_name||company?.name_en||f.facility_id,
   state:f.region_id?.split('-')[1],city:f.address,ref,
   search:[f.facility_name,company?.name_en,company?.name_ko,company?.aliases,f.operator_company_id].join(' ').toLowerCase()};
 });
}
function coreMapPage(records,params){
 const [west,south,east,north]=params.get('bbox').split(',').map(Number);
 const region=params.get('region'),state=params.get('state'),q=params.get('q').trim().toLowerCase();
 const offset=Number(params.get('offset'));
 const markers=records.filter(r=>!params.get('naics')&&(!state||r.state===state)&&
  (!region||region===r.region_id)&&r.search.includes(q)&&r.latitude>=south&&r.latitude<=north&&
  (west<=east?r.longitude>=west&&r.longitude<=east:r.longitude>=west||r.longitude<=east));
 return {markers,rows:markers.slice(offset,offset+30),total:markers.length,core:true};
}
function mapDetail(r,returnTo='?return='+encodeURIComponent(publicPath()+publicSearch())){
 if(!r.facility_id)return link('/facilities/'+r.registry_id+returnTo,ivHomeEn()?'Site details →':'시설 상세 →');
 const precision=r.geocoding_precision==='permit_one_arcminute_approximation'?'허가 자료 근사 위치':r.geocoding_precision==='permit_representative_point'?'허가 자료 대표 지점':r.geocoding_precision;
 return '<p class="note">'+esc(precision||'위치 정밀도 미상')+'</p>'+(r.ref?.url?source(r.ref.url,'좌표 출처 ↗'):esc(r.coordinate_source||''));
}
async function registryTerm(value){
 const q=value.trim();
 if(!/[가-힣]/.test(q))return q;
 try{
  const catalog=await scCatalog();
  const match=catalog.entities.find(n=>n.name===q||String(n.aliases||'').split(';').includes(q));
  return match?.name_en?.replace(/ (Corporation|Inc\.?|Company)$/i,'')||q;
 }catch{return q;}
}
async function renderMap(token){
 title('시설 지도','같은 검색 조건으로 지도와 시설 목록을 함께 살펴보세요.');
 const p=query();$('view').innerHTML=tabs('map')+`<form id="map-filter" class="filterbar"><div class="field grow"><label for="map-q">시설명</label><input id="map-q" name="q" maxlength="160" value="${esc(p.get('q')||'')}" placeholder="예: Intel"></div><div class="field"><label for="map-state">활동 주</label><select id="map-state" name="state"><option value="">전체 주</option>${['CA','WA','OR','ID','WY','MT','AK'].map(s=>`<option ${s===p.get('state')?'selected':''}>${s}</option>`).join('')}</select></div><div class="field"><label for="map-naics">NAICS</label><input id="map-naics" name="naics" value="${esc(p.get('naics')||'')}" maxlength="6" pattern="[0-9]{2,6}"></div><div class="field"><label for="map-region">조사 경계·목록 범위</label><select id="map-region" name="region"><option value="">선택 안 함</option>${Object.entries({...regions,'US-CA-BAY9':'Bay9 (9카운티)','US-CA':'CA 전체'}).map(([id,name])=>`<option value="${id}">${esc(name)}</option>`).join('')}</select></div><button class="primary">지도 검색</button><button type="button" id="map-reset">전체 범위</button></form><p id="map-scope" class="note">좌표가 있는 등록 시설만 표시합니다. 숫자 마커는 화면 집계이며 개별 시설이 아닙니다. 지도를 이동하면 목록도 갱신됩니다.</p><div class="map-workspace"><section class="panel"><div id="workspace-map" aria-label="등록 시설 지도"></div><p id="map-status" class="note panel-pad" role="status">시설 위치를 불러옵니다…</p></section><section class="panel"><div class="panel-heading"><h2>현재 지도 안의 시설</h2><span id="map-count"></span></div><div id="map-results" class="map-results"></div><div class="pagination"><button id="map-prev" disabled>이전</button><span id="map-page"></span><button id="map-next" disabled>다음</button></div></section></div>`;
 if(!window.L){$('map-status').textContent='지도 라이브러리를 불러오지 못했습니다. 목록 탐색을 이용하세요.';return;}
 ivFlowHeader(token);
 const term=await registryTerm(p.get('q')||'');if(token!==generation)return;
 const alaska=p.get('region')==='US-AK'||p.get('state')==='AK';const displayLongitude=lon=>alaska&&lon>0?lon-360:lon;const point=r=>[r.latitude,displayLongitude(r.longitude)];let tileUnavailable=false;
 const map=workspaceMap=L.map('workspace-map',{minZoom:2,maxZoom:18,worldCopyJump:!alaska,maxBounds:[[-85,alaska?-200:-180],[85,180]],maxBoundsViscosity:1}).setView([44,-120],4);
 L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'© OpenStreetMap contributors',maxZoom:18}).on('tileerror',()=>{tileUnavailable=true;if($('map-status'))$('map-status').textContent='배경 타일을 불러오지 못했습니다. 저장 좌표와 목록은 계속 확인할 수 있습니다.';}).addTo(map);
 $('map-region').value=p.get('region')||'';
 const area=p.get('region');if(area){try{const boundary=await get('/api/workspace/boundaries?region='+encodeURIComponent(area));if(token!==generation)return;if(boundary.ready){const overlay=L.geoJSON(boundary,{coordsToLatLng:c=>L.latLng(c[1],displayLongitude(c[0])),style:{color:'#6d46a1',weight:2,fillOpacity:.04},onEachFeature:(f,l)=>l.bindTooltip(esc(f.properties.NAME||''))}).addTo(map);if(!p.has('lat'))map.fitBounds(overlay.getBounds());const note=document.createElement('p');note.id='map-boundary-note';note.className='note';note.textContent='Census 2024 일반화 경계 · CA 48/Bay9는 프로젝트 운영 선택. 시설 범위는 EPA에 보고된 주·카운티명과 정확히 일치하는 기록으로 제한합니다.';document.getElementById('map-filter').after(note);}}catch(e){notice(e.message,true);}}
 let core=null,fitSearch=!!p.get("q")&&!p.has("lat");
 const markers=L.layerGroup().addTo(map);let sequence=0,currentOffset=0,total=0;
 function rememberViewport(){
  if(token!==generation)return;
   const n=new URLSearchParams(p);n.set('lat',map.getCenter().lat.toFixed(5));n.set('lng',map.getCenter().lng.toFixed(5));n.set('zoom',map.getZoom());history.replaceState(history.state,'','/map?'+n);renderedLocation=publicPath()+publicSearch();
 }
 async function refresh(offset=0){
  $('map-status').textContent=ivHomeEn()?'Searching registered sites…':'등록 시설을 검색하고 있습니다…';
  const seq=++sequence;currentOffset=offset;const b=map.getBounds();const wrap=v=>((v+180)%360+360)%360-180;const fullWorld=b.getEast()-b.getWest()>=360;const west=fullWorld?-180:wrap(b.getWest()),east=fullWorld?180:wrap(b.getEast()),south=Math.max(-85,b.getSouth()),north=Math.min(85,b.getNorth());
  const params=new URLSearchParams({region:p.get('region')||'',q:term,state:p.get('state')||'',naics:p.get('naics')||'',zoom:map.getZoom(),bbox:[west,south,east,north].join(','),offset});
  try{
   let d;
   if(!core){
    try{d=await get('/api/workspace/map?'+params);}
    catch(err){
     if(err.errorType!=='OperationalError')throw err;
     core=await loadCoreMap();
    }
   }
   if(core)d=coreMapPage(core,params);
   if(token!==generation||seq!==sequence)return;total=d.total;markers.clearLayers();
   if(d.source==='epa_frs_state'){
    const en=ivHomeEn();
    $('map-scope').textContent=(en?'EPA FRS · Registered locations across seven states. Name matches do not establish ownership. Numbers indicate clusters.':'EPA FRS · 미국 7개 주 등록 시설입니다. 이름 일치는 소유 관계를 의미하지 않습니다. 숫자는 시설 묶음입니다.')+(term?' · '+term:'');
   }
   if(d.core){
    $('map-scope').textContent='EPA 시설 DB를 사용할 수 없어 기본 DB의 좌표 보유 시설 '+core.length+'곳만 검색합니다. 전체 시설 목록이 아닙니다.';
    if($('map-boundary-note'))$('map-boundary-note').textContent='Census 2024 일반화 경계 · 기본 DB에서는 선택한 지역 코드와 일치하는 시설만 표시합니다.';
    $('map-naics').disabled=true;
    $('map-naics').placeholder='EPA DB 필요';
    if(fitSearch&&d.total){
     fitSearch=false;
     map.fitBounds(d.markers.map(point),{maxZoom:13,padding:[40,40],animate:false});
     if(seq!==sequence)return;
    }
   }
   const single={};for(const r of d.markers){
    if(r.count>1){L.marker(point(r),{icon:L.divIcon({className:'cluster-marker',html:`<span>${fmt(r.count)}</span>`,iconSize:[44,44]})}).on('click',()=>map.setView(point(r),Math.min(18,map.getZoom()+2))).addTo(markers);}
    else{const marker=L.circleMarker(point(r),{radius:7,color:'#245ad5',fillOpacity:.85});marker.bindPopup(()=>`<strong>${esc(r.name)}</strong><p>${mapDetail(r)}</p>`).on('click',()=>document.querySelectorAll('[data-map-id]').forEach(el=>el.classList.toggle('selected',el.dataset.mapId===r.registry_id))).addTo(markers);single[r.registry_id]=marker;}
   }
   rememberViewport();
   $('map-count').textContent=fmt(total)+(ivHomeEn()?' sites':'개');
   $('map-page').textContent=total?`${fmt(offset+1)}–${fmt(Math.min(total,offset+30))} / ${fmt(total)}`:'0';$('map-prev').disabled=!offset;$('map-next').disabled=offset+30>=total;
   $('map-results').innerHTML=d.rows.map(r=>`<article class="event" data-map-id="${r.registry_id}"><button class="map-select" data-id="${r.registry_id}">${esc(r.name)}</button><p class="note">${esc(d.core?r.address||r.state:[r.city,r.state].filter(Boolean).join(', '))}</p>${mapDetail(r,'?return='+encodeURIComponent(publicPath()+publicSearch()))}</article>`).join('')||empty(d.core&&p.get('naics')?'NAICS 검색은 EPA DB가 필요합니다. 지도 검색을 다시 눌러 NAICS 조건을 해제하세요.':'현재 범위에 조건과 좌표가 일치하는 시설이 없습니다.');
   document.querySelectorAll('.map-select').forEach(button=>button.onclick=()=>{const r=d.rows.find(row=>row.registry_id===button.dataset.id);if(!r)return;
    document.querySelectorAll('[data-map-id]').forEach(el=>el.classList.toggle('selected',el.dataset.mapId===r.registry_id));
    if(!single[r.registry_id])map.setView(point(r),Math.max(14,map.getZoom()),{animate:false});if(single[r.registry_id])single[r.registry_id].openPopup();else L.popup().setLatLng(point(r)).setContent(`<strong>${esc(r.name)}</strong><p>${mapDetail(r)}</p>`).openOn(map);});
   if(ivHomeEn())ivTranslateControls($('map-results'),true);
   $('map-status').textContent=ivHomeEn()?`${fmt(total)} sites in view. ${d.truncated?'Zoom in for more results.':'Select a site to locate it.'}`:`현재 범위 ${fmt(total)}개 · ${d.core?'기본 DB · 표시 위치는 원문 기준입니다.':d.truncated?'집계 표시 한도 도달: 확대해 주세요.':'지도를 확대하면 개별 시설이 표시됩니다.'}${tileUnavailable?' 배경 타일 일부를 불러오지 못했습니다. 저장 좌표와 목록을 이용하세요.':''}`;

  }catch(e){if(token===generation&&seq===sequence){
    markers.clearLayers();
    $('map-count').textContent=$('map-page').textContent='';
    $('map-prev').disabled=$('map-next').disabled=true;
    $('map-results').innerHTML=empty('시설 목록을 불러오지 못했습니다. 지도 검색을 다시 눌러 주세요.');
    $('map-status').textContent='지도 자료 오류: '+e.message;
   }}
 }
 const lat=Number(p.get('lat')),lng=Number(p.get('lng')),zoom=Number(p.get('zoom'));if(p.has('lat')&&Number.isFinite(lat)&&Number.isFinite(lng)&&lat>=-85&&lat<=85&&lng>=(alaska?-200:-180)&&lng<=180)map.setView([lat,lng],Math.max(2,Math.min(18,zoom||4)));
 else if(p.get('state')==='AK')map.fitBounds([[50,-179],[72,-129]]);
 let pending;map.on('moveend',()=>{rememberViewport();clearTimeout(pending);++sequence;pending=setTimeout(()=>{if(token===generation)refresh();},180);});$('map-prev').onclick=()=>refresh(Math.max(0,currentOffset-30));$('map-next').onclick=()=>refresh(currentOffset+30);
 $('map-filter').onsubmit=e=>{e.preventDefault();navigate('/map?'+new URLSearchParams(new FormData(e.target)));};$('map-reset').onclick=()=>navigate('/map');
 await refresh();
}
