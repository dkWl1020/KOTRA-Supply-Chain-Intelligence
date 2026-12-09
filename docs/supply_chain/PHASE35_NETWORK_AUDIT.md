# Phase35 전체 기업 네트워크·조사 동선 검수

허용: workspace-layout.js/css, workspace-supply-chain.js, workspace-case.js, tests/test_graph_labels.py, 진행 문서. 기존 dirty 보존. 검수: 공개 snapshot75기업의 PC1440/모바일390 전체 관계 범위1Hop 실제 UI 렌더, 이름 겹침/선 렌더/빈 상태/넘침 검사, 고연결 기업과 직접 이슈 기업의 상세→이슈→대응→공급망. 추가2–3Hop/산업 생태계 표본, 단위 계약·exact 격리 validate/unittest·공개 smoke/자산 대조. 자료: 기존 검토된 phase34 snapshot75기업/61관계, 새 위험·관계 생성 없음. 복구: runtime/phase35_20261208/before 및 patches/phase_35.patch. 개인 DB/브라우저 조사 기록·키·AI한도/호출 변경 없음.

1차 실제 UI75×2: PC 이름쌍 겹침0, 모바일 트라이던트 시푸드–E.C.필립스 이름쌍 겹침1. 선 path/stroke 누락0·페이지 넘침0. 관계 없는11기업의 빈 화면22회는 정상 빈 상태로 분리. 기본 상태 검사의 렌더 타이밍에 따라 전체 보기 후 위치가 달라질 수 있으므로 보수적으로 겹침 방지 배치를 구현한다. 나머지는 후속 검수에서 기록한다.

## 수정·검수의 실제 범위

허용 파일에 workspace-risk.js 및 workspace-supply-chain.js 포함. scReadableGraph 중복 선언을 하나로 정리하고, 화면 픽셀 크기를 유지하면서 보이는 노드의 이름 사각형이 다른 이름/노드와 충돌하지 않는 후보 위치를 결정한다. 캔버스 가장자리 안에서 배치하되 화면 밖 회사들을 강제로 화면 가장자리에 몰지 않는다. 미니맵은 찾기·배치·다운로드 안에 보존, 조작 안내는 footer로 이동해 노드명을 덮지 않는다. 좁은 화면 mouse hover 팝업 중지/Enter 및 scroll·resize 닫기/기존 이벤트 AbortController 정리. 현재 SVG에 조사 경로가 없으면 강조·흐리기 도구를 만들지 않고, 비강조 선도 opacity0.5를 유지한다. 관계 topology/데이터/계획·역사 구분은 변경하지 않는다.

기업 상세 이슈 박스는 company_ids 직접 일치와 ivPaths의 실제 공급망 경로를 구분해 1–2Hop 조사 연결도 제공한다. 엔비디아·AWS·델·대한항공·GE의 연결은 피해·규정 적용 확정이 아니다. 해당 이슈가 없으면 가짜 이슈를 추가하지 않는다.

### 실제 UI 재검수

동일한 기존 공식 public-data snapshot, 루프백8035 개인 저장소에서 수행. UI의 중심 기업 select→탐색 submit으로75기업 모두 열고 실제 렌더 DOM 경계·path/stroke/페이지 overflow 검사. PC1440×900 및 모바일390×844 총150건(75×2), 기본1Hop/상하류/투자·기타 포함 관계 all. 화면에 중심점이 들어온 노드 이름의 사각형 쌍 및 다른 노드 사각형 침범0, path/stroke 렌더 누락0, 페이지 overflow0. 관계가 없는11기업의 empty22회 정상. 이는 모든 픽셀/모든 줌/모든 드래그 좌표/모든 기간 조합을 증명하는 검수가 아니다. 읽기 배율의 많은 기업은 드래그 탐색을 유지한다. 주요 기업은 스크린샷도 직접 확인했다.

엔비디아14nodes/14edges, 보잉5/5(all), AWS4/5, 베스타스4/5, 론자3/4, 대한항공3/4, 트라이던트5/4, AMD5/4, GE4/4, 마이크론4/3, 델4/3, 머스크3/3. 기본 supply 범위와 all 범위의 관계 수는 다를 수 있다.

고연결12기업×2 실제 기업 선택(Enter)→근거 패널→기업 상세24회 성공. 기존 연결 이슈가 있는7기업(엔비디아2·보잉4·AWS2·대한항공4·GE4·마이크론2·델2)은 각 화면에서 이슈→대응(actions pane)→같은 기업 관계망 복귀14회 성공. 나머지5기업(베스타스·론자·트라이던트·AMD·머스크)은 기존 조사 이슈 없음으로 구분하고 상세 열기/닫기 확인. 보잉 공급사 품질보증 감독 최신 이슈의 대응·기업 맥락 추가 확인. 모바일 팝업 수정 및 강조 수정 후 엔비디아/보잉×PC·모바일 핵심4회 재검수도 성공.

추가2–3Hop: 보잉7nodes/8edges, 엔비디아2Hop20/22·3Hop23/25, PC1440 및 모바일390×900 총8건, 표시 이름 겹침/노드 침범/선 누락/페이지 넘침0. 반도체 생태계21nodes/22edges 및 항공우주7/8 표본 검수. 보잉 이슈에서 반도체로 이동 후 관련 경로가 없을 때 dimmed0/focus control 없음 확인. 최종 PC 보잉/모바일 엔비디아 screenshot 및 console errors0.

validate exit0/unittest exit0·381 tests OK51.297초. 신규3 Node 기반 배치 계약: 이름/다른 노드 회피, 가장자리·결정성, 화면 밖 노드 간섭 방지. 최종 stage→격리 mirror/JS syntax/hash 일치. 운영core는 기존 phase32 온라인 backup 기반 mirror 재사용, 새 DB 쓰기/외부 자료 수집/AI 호출 없음. 로그 runtime/phase35_20261208/final_validate.log/final_unittest.log. 공개 반영 검수는 아래 후속 기록으로 분리한다.
