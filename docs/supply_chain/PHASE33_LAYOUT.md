# Phase33 코발트·메뉴 복원·리스크/관계도 우선 배치

허용 파일: web/workspace.html/js, 신규 workspace-layout.js/css, 이 문서와 진행 문서. 기존 변경 보존. 새 의존성/자료 수집/운영 DB 변경/AI 호출 없음.

수용 조건: 코발트 고정·테마 선택 제거, 접힌 KOTRA 한 줄, 항상 보이는 메뉴 펼치기/접기와 모바일 Escape 닫기, 아이콘 이름 제공. 작은 맥락 바와 질문 편집 유지. 홈 리스크 우선/소개 검색 접기, 탐색 주요 필터와 추가 필터/현재 조건 구분, 공급망 관계도를 주 설정 바로 아래 배치하고 안내·예시는 아래 접기. PC/모바일 실제 화면·키보드/질문/필터/기업 상세 및 공개 배포 확인. exact validate/unittest·JS syntax와 배포 bytes/secret 검증.

자료 출처: 기존 검토된 phase32 public-data snapshot만 재사용. 기존 리스크 분류·관계 원문·개인 기록·백업은 변경하지 않는다. 회귀 검수는 운영 DB가 아닌 기존 온라인 backup 기반 격리 mirror에서 수행한다.

복구: runtime/phase33_20261208/before 및 baseline.json, patches/phase_33.patch. 현재 작업 수정만 복구하고 기존 dirty/사용자 기록을 되돌리지 않는다. 공개 반영은 검토된 source 및 gh-pages normal push.

## 구현 및 실제 격리 화면 검수

허용 파일에 web/workspace.css, workspace-case.js 추가: 접힘 CSS의 `.collapsed nav`가 모든 본문 nav를22px/상단40px로 키우는 원인을 `.collapsed .sidebar nav`로 한정. 맥락 재렌더 후에도 작은 설정 영역이 유지되도록 호출 연결. 추가 런타임은 workspace-layout.js/css이며 순서는 case→layout→workspace. 현재 선택 질문은 한 줄 말줄임/title·조사 설정에서 수정/초기화 가능. 기존 질문·바구니·메모는 삭제/변환하지 않는다.

1. PC1440×900: 메뉴 접기→상단 메뉴 펼치기→키보드 Enter로 복원. 접힌 로고 높이28px/nowrap, 본문 nav13.6px로 독립. 테마 select/화면 설정 제거, 코발트 적용.
2. 홈 PC 맥락85px/리스크 top274px. 모바일390×844 맥락79.5px/리스크 top285px·문서375px, 리스크3건·변화/공급망/대응 링크 읽기 확인. 소개 검색은 기본 접힌 상태.
3. 공급망 모바일: 캔버스 top518px/viewBox346×400, 화면 크기 변경 시 실제 viewBox 재계산. 마이크론 node→근거 패널→기업 상세 열림/닫힘, drawer 폭375px, 메뉴 열림240px/Escape 닫힘·버튼 포커스 복원.
4. 조사 설정→질문 수정→저장하면 설정 닫힘/맥락79.5px 복원, 3 대응 정리 이동 시 같은 질문·actions pane 유지. 검수 질문은 port8033 격리 브라우저의 synthetic 입력이며 공개 artifact에 넣지 않았다.
5. 탐색에서 추가 필터 기본 닫힘→정책·규제 적용→현재 조건/추가 필터 자동 열림. 이슈→품목→기업 결과 순서, 기존 form submit 유지. 가로 넘침 없음. 최종 로컬 browser console errors0.

validate exit0/unittest exit0,378 tests OK29.241초. 운영 core 대신 phase32의 온라인 backup 기반 격리 mirror 재사용, exact stage→mirror/hash 일치·JS syntax 통과. 로그 runtime/phase33_20261208/final_validate.log 및 final_unittest.log. 순수 화면 변화에 구현을 반복하는 신규 단위 테스트는 추가하지 않고 실제 브라우저 동작으로 검수했다.

공개 반영 후 별도 smoke/파일 대조 결과를 덧붙인다.

## 최종 공개 반영 및 push 완료

실행 source **21fd4a1b4a91c5a282435a78fb7fa86b471c7b2b**, Pages **8a6ab6f19ddf763d1e11760b44240b27384050ad**. Pages built/익명 HTTPS200/44개 공개 파일 전체 Git blob bytes 일치. 기존 공개 데이터 hash232c5b904f72c4f75f6e63d71e89d1af5bb25d3ce6a2e1a846fa8ed5695e4585 유지. https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/

공개 실제 브라우저 PC1440: 테마 없음/새 layout JS 로드, 맥락85.1875px, 관계도top604px(이전 검수1068px). 메뉴 접힘→로고28px/본문nav12px/메뉴 펼치기 버튼→복원 확인. 모바일390: 문서375px/맥락79.5px/캔버스top518px/viewBox346×400, 스크린샷에서 실제 마이크론·삼성전자·엔비디아·아이다호파워와 연결 표시. 메뉴 열기/Escape 닫기/홈 이동, 홈 리스크top285px, 테마 선택 없음, 가로 넘침/console error0. 공개 origin에는 테스트 질문·보고서·바구니를 추가/가져오기하지 않았다.

새 AI 요청/Worker/한도 변경 없음. 적재시점 비노출. source 및 gh-pages normal push 완료, 후속 기록 commit은 실행 소스와 공개 artifact를 바꾸지 않는다. patch 정·역 check/apply exit0. 최종 패치/증거 runtime 체크포인트 보관. 요청한 범위의 필수 잔여 없음.
