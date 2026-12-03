# Phase25 기업 상세·홈·공급망 네트워크 개선

작성: 2026-12-02 America/Los_Angeles. 사용자 요청은 기업 상세의 정보 부족, 경직된 세로/격자 관계도, 지도 아래 큰 여백과 불필요한 문구 개선이며, 완료 후 push를 명시적으로 승인했다. 중간 격자 시안에 대한 재지시를 반영해 **최종 기본 배치에서 격자를 제거했다.**

## 최종 동작

- 기업 패널: 기업 개요/공급망/시설/원문4개 탭. 제품과 사업, 공급하는 제품과 조달하는 투입요소를 구분한다. 직접 공급사·고객사 도해와 제품·계약별 원문, 날짜·계획/협약/역사 표시, 시설명·주소·상태, 관련 발표를 연결한다. 기존 자료가 없는 기업에 Micron의 프로필이나 임의 수치를 채우지 않는다.
- Micron 공식 회사·제품 페이지에서 사업 소개·Boise본사·DRAM/NAND/NOR와 HBM3E/H200 제품 정보를 보충했다. 제품 페이지를 홈페이지로 잘못 표시하던 링크도 공식 홈페이지로 구분했다. 전력 조달을 판매 제품으로 보여주지 않는다. 가짜 시장점유율·재무·공급 능력·추가 거래선 없음.
- 기본 공급망: 원형 기업 노드+바깥 이름, 산업 색상, 관계 방향 화살표. 연결 인력/노드 척력/중앙 안정화/타원형 라벨 충돌 완화를320회 수행하는 자체 vanilla JS 배치다. 고정 행·열 또는 균등 격자 위치를 사용하지 않는다. 중복 제품 관계를 거래량 가중치처럼 사용하지 않도록 동일 기업쌍의 배치용 spring은1개로 계산하되 원래 모든 관계선은 보존한다. 연결된 기업은 자연스럽게 모이고 직접 연결이 없는 기업도 임의 선으로 붙이지 않는다.
- 전체 보기/읽기 크기/크게 보기, 이름 찾기·연결 강조·드래그·pan/zoom·계획 숨김·원문·조사 저장 유지. 복잡한 망은 제품명을 기본으로 숨기고 선택한 관계선/hover에서 표시한다. 사용자가 제품명 표시를 켜 전체 라벨을 볼 수 있다. 기존 방향성 흐름도는 선택 가능한 보조 보기로 유지했다. 배치 위치/거리·선 굵기를 거래량·물리 거리·실제 운송 경로로 해석하지 않는다.
- 홈: 지도와 오른쪽 발표의 높이를 강제로 맞추지 않는다. 지도340px+별도 제품/서비스 경로 패널, 기업 조사,13산업별 실제 제품 연결 카드로 구성. 출처의 긴 검수 메모를 발표 제목으로 사용하지 않고 기업명·제품명으로 표시한다. 지역은 지도/지역 사건 범위이며 전 세계 기업 연결을 해당 지역 생산량으로 바꾸지 않는다. 적재시점 비노출 유지.
- PNG/SVG 저장: XML 검증·스타일 포함·이동한 노드까지 bounds에 반영, PNG는 기존 CSP가 허용한 data: 이미지로 생성. 새 창 blob URL 이동은 이 브라우저 정책에서 차단되어 사용하지 않고, 현재 화면 안의 미리보기로 제공한다. 정책이나 CSP를 완화하지 않았다.

## 참고한 공급망 시각화와 배치 원칙

- [Linkurious 공급망](https://linkurious.com/supply-chain-solution/): 기업·부품·시설을 연결한 망에서 선택 대상을 중심으로 탐색하는 제품 사례.
- [Neo4j 공급망 시각화](https://neo4j.com/blog/developer/supply-chain-neo4j-gds-bloom/): 연결 구조를 탐색하는 공급망 그래프 사례. 외부 사례의 거래 데이터를 우리 데이터로 복제하지 않았다.
- [Cytoscape 배치 가이드](https://blog.js.cytoscape.org/2020/05/11/layouts/): 격자/계층 배치와 force 기반 관계망의 용도 구분.
- [D3 force](https://d3js.org/d3-force), [link](https://d3js.org/d3-force/link), [collide](https://d3js.org/d3-force/collide): 연결·척력·충돌 완화 방식 참고. D3/Cytoscape 패키지나 외부 런타임을 새로 설치하지 않았다. 자체 구현을 fCoSE 구현이라고 부르지 않는다.

## 공식 데이터

Micron [기업 소개](https://www.micron.com/about/company/corporate-profile), [데이터센터 메모리](https://www.micron.com/products/memory/data-center-memory). 두 원문 실제 다운로드와 SHA를 ignored runtime/ui25_20261202/micron_sources.json에 보존. reference source에는 URL·publisher·검토일·범위·raw SHA. 운영 core/시설 DB 쓰기 없음. 기존 source/관계 삭제 없음. 신규 profile는 optional overlay이며 모든 기업의 재무·생산능력 확보를 뜻하지 않는다.

## 실제 수락과 한계

- 격리 source mirror+core online backup DB, Python3.11.9: `python run.py validate` exit0; `python -m unittest discover -s tests -v` exit0 **334 tests OK (38.251s)**. stdout/stderr 원문은 runtime/ui25_20261202/{validate.log,unittest.log,verification.json}. 마지막 inline 이미지 미리보기 보완은 JS syntax와 아래 실제 브라우저로 별도 검증.
- 신규 의미 테스트: 기업 입력/출력/소유 구분·XSS escape, 빈 기업에 타사 정보 차용 없음,37노드 비격자 배치·결정성·타원 라벨 분리. 기존 사이클·방향·날짜·150/300 제한 테스트 유지. 새 알고리즘은 grid 코드/격자 전제 테스트를 대체했다. 최종 자동 검증 실패 없음.
- 실제 화면: 홈1440/1024/768, 기업 패널1440/390에서 개요/공급망/시설·원문·키보드 탭, 지도 카드의 빈 높이 제거, 관심 품목 대화상자 확인. 최종 원형 망은 NVIDIA19노드19관계, 계획 숨기기14노드13관계, 네트워크/흐름도 전환, 노드/선 강조·찾기·크게 보기·모바일 읽기 크기 확인. 실제 노드 드래그 후 transform 변경 확인. JS error/warn 없음. 모든 기기의 보편 성능·접근성 인증은 아니다.
- 최종 원형 망 PNG 생성 후 현재 페이지 이미지 decode 성공:1509×1638 pixels, complete=true. SVG XML 검증도 저장 경로에서 수행한다. in-app의 OS 다운로드 저장 경로는 도구 지원 한계로 확인하지 않았고, downloadMedia/waitForEvent 장시간 정지 경로는 재사용하지 않았다. 실제 파일 저장 완료로 과장하지 않는다.
- 이전 phase24 확장 보고서 HTML/PDF/DOCX6개 HTTP 첨부/형식 검증에 더해, 이번에 PDF6페이지·DOCX7페이지를 렌더/시각 확인했다. 겹침/페이지 바깥 잘림은 없었으며 Word 네이티브 엔진 검증은 아니다. 이 보고서는 고정 스냅샷의12기업 요약 도해로, 새 대화형 네트워크와 동일한 배치가 아니다. PDF 첫 페이지 뒤 큰 표가 다음 페이지로 넘어가는 기존 여백이 있으며 이 요청의 홈페이지 지도 여백과 구분한다.

## 파일·보존·push

새 `web/workspace-company-brief.js`, `tests/test_company_brief_ui.py`; 기존 supply-chain/network-visuals/supply-home/css/html, reference JSON, 진행·설계 문서/README를 수정. phase25.patch는 이번 시작303파일(원래302+README추가)의 원문/해시와 비교한 후속 변경만 저장한다. 이전 patch23/24 보존. 정·역적용 검사와 manifest를 runtime/ui25_20261202에 보존한다. 롤백은 이번 hunks만 적용하고 기존 dirty/untracked·사용자 연구 자료·raw는 유지한다.

원격 public 저장소에 이번 화면이 작동하려면 아직 미추적이던 기존 API·ingest·workspace 모듈도 필요하다. 파일별 allowlist로 제품 소스·공식 참조·tests·실행 helper·선택 문서만 검토/commit한다. inputs/.env/runtime/DB/원문사본/연구내용/ZIP/개인 Figma 검토 기록은 추가하지 않는다. 기존 로컬 개발 기록과 사용자 변경은 삭제·롤백하지 않는다. push 결과/커밋은 Git 원격 해시로 별도 확인한다. 외부 서버 배포는 하지 않는다.

## 공개 소스 트리 최종 gate

실제 stage된 파일만 `git checkout-index`로 별도 트리에 내보내고 core를 online backup해 `python run.py validate` exit0, `python -m unittest discover -s tests -v` exit0, **334 tests OK (29.506s)** 재확인했다. 운영 DB/수집 캐시/개인 기록을 복사해 소스를 채우지 않았다. 원형 배치150노드299관계 순수 JS 계산291.07ms(이 장비1회, UI 전체 성능 아님). PNG 최종 인라인 미리보기에서 실제1509×1638픽셀 decode 완료. 공개 commit은 제품 소스275파일이며 로컬 생성 phase25.patch는 public commit에서 제외해 보존한다. 기존 비공개 작업 문서·미추적 패치/ZIP·Figma 댓글 기록도 이번 공개 소스에 추가하지 않는다.
