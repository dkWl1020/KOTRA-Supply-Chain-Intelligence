# Phase32 조사 맥락·바구니·리스크에서 대응까지

허용 파일: workspace-case.js/css(신규), workspace.html/js, workspace-risk.js, workspace-supply-chain.js, workspace-company-brief.js, workspace-investigation-reports.js, workspace-investigation.js, workspace-research.js, test_investigation_flow.py, 진행 문서. 새 런타임 의존성/운영 DB 쓰기/공유 개인 기록/새 공급망 수집 없음.

검수: 모델명 상세 접기·고정 검토 문구 제거, 저장 브리핑과 내 질문 결과 구별, 질문/이슈/기업/품목 유지와 명시 초기화, 관계 강조, 바구니 선택·제외·보고서/대응 기록·백업 병합·실패 처리. 기존 자료 삭제/메모 덮어쓰기 금지.5개 실제 공개자료 시나리오(정책, 공급망, 안전 이슈, 일정, 보고서) PC/모바일 및 공개 검수. exact isolated validate/unittest와 syntax/secret/privacy/배포 asset hash, patch 정·역 적용.

출처: 기존 검토된 공식 공개 snapshot과 기존 원문 링크만 재사용. 관계 강조는 조사 경로이며 피해 추론 아님. 개인 질문·메모·대응·바구니는 browser-only, 개인 질문은 URL에 넣지 않음. AI 공급자 호출/키/공개 한도 변경 없음.

복구: runtime/phase32_20261208/before 및 baseline.json, patches/phase_32.patch. 새 storage key는 기존 notebook/risk tasks를 삭제·이관하지 않음. 이전 dirty 전체 reset 금지. 정상 검수 후 reviewed files와 공개 artifact만 normal push.

## 구현·로컬 화면 검수

- 기존 notebook의 저장 자료는 그대로 두고 별도 browser-only 바구니에 ID·선택 제외·담았던 이슈/품목 맥락만 보관한다. 바구니에서 빼기는 원본 삭제가 아니다. 질문은 URL/공개 artifact에 넣지 않는다. 이슈를 바꾸면 이전 질문은 초안으로 보존하고 이전 이슈로 돌아올 때 복원한다. 다른 기업을 단순 열람했다고 적용 기업으로 자동 확정하지 않는다.
- 변화→공급망→대응 단계 및 현재 단계 표시, 이슈 경로/선택 품목의 기존 관계 강조. 기업 상세에서 선택 이슈·적용/대응으로 복귀. 회사/관계/경로/품목 및 기존 시설·사건 저장을 공통 바구니와 연결한다.
- 모델명은 기본 닫힌 분석 정보에만 표시. 고정 담당자 검토 전 문구 제거. 저장된 이슈 브리핑은 닫힌 별도 details, 새 질문 결과에는 내 질문에 대한 분석 표시. 반복 범위 설명은 접힌 영역으로 줄였다.
- 보고서는 선택한 원본 snapshot·원문·시각화를 보존하고 조사 질문/범위를 앞에, 선택 이슈의 개인 대응 기록을 별도 섹션에 넣는다. 제외 checkbox는 보존한다. 저장 실패 시 기존 자료를 삭제하지 않고 생성된 기본 초안을 보존한다. 백업에 질문/바구니를 포함하고 현재 질문·동일ID 자료를 보존하며 병합한다.
- 실제 검수에서 기존 대응 기록의 textarea/붙여넣기 저장 누락을 발견해 input/change 모두 저장하도록 수정. 일정 다운로드는 연결된 공통 다운로드 함수로 통일. 초기 ICS 다운로드 관찰 중 브라우저 연결 만료가 있었으나 수정 후 실제 파일 다운로드 확인. 모바일 바구니로 좁아진 검색창은 별도 행으로 확보했다.

### 다섯 실제 화면 시나리오 (격리한8032 공개자료 미리보기)

1. CHIPS 이슈→조사 질문 저장→AI 조사→저장된 브리핑 열기: 모델 상세 닫힘/고정 검토 문구 없음. 공급망 단계로 이동해 같은 질문·CHIPS·마이크론 유지.
2. 마이크론 네트워크 node→기업 상세→시설→바구니 담기→경로 담기: 실제 시설 원문 및 제품/공급·고객 정보, 바구니2개 확인.
3. 기업 탐색에서 보잉 검색→기업 상세의 FAA 공급사 감독 이슈→대응 정리: 상태 대응 중·담당/서류 확인 메모 입력, 근거 담기. 보고서에서 담당자와 메모가 살아 있음을 재검수.
4. 관련 일정→다음 예정 일정(2027-01)→BIS 의견 제출 일정 관심 저장→이슈→대응: 자발적 의견 제출 조건 문구와 이슈 변경 확인. 실제 ICS3463bytes/20270119 포함.
5. 바구니4개에서 기업1개 제외→선택 근거 보고서→편집/미리보기/HTML·DOCX 다운로드. 바구니의 이전 마이크론 경로를 열면 원래 CHIPS 질문 복원 및 보고서 서두 반영. 개인 백업 다운로드·재가져오기 후 중복 없이4개/제외1개/질문·대응 유지.

다운로드: C:/Users/dkWl1/Downloads/kotra_report (2).html(11073bytes), kotra_report (2).docx(51351bytes), kotra-personal-research (1).json, kotra-official-calendar (1).ics. HTML 전체에서 질문·담당·SVG·공식 링크 확인. DOCX ZIP integrity/XML·질문·담당·차트 이미지1개·공식 원문 확인. DOCX 페이지 렌더/PDF 인쇄 창 조작까지 새 검수했다고 주장하지 않는다.

모바일390px: 문서375px/맥락340px, 바구니 scrollWidth342px/right366.8px, 검색 input258px. 브라우저 console error0. 전체5개는 격리 저장소에서 수행하여 기존 공개 사이트 사용자의 메모/대응/보고서를 덮어쓰지 않았다. 공식 근거는 기존 공개 snapshot이며 검수 질문·담당/메모는 synthetic 개인 테스트 기록이다.

최종 exact staged source: validate exit0 /378 tests OK(60.159초), 신규7개 Node-vm 기반 Python 계약(질문 전환/바구니 실패·중복/백업 병합·실패복구/보고서 범위/기존관계강조/모델정보 숨김). 기존 provider12 계약 포함. 운영core 온라인backup/integrity_check가 있는 격리 mirror, stdout/stderr/exit/hash runtime final 로그. 새 Python dependency 없음. 공개 반영 후 별도 검수 증거를 덧붙인다.

## 최종 공개 반영

실행 source9ed48d7f0bdde2b7bcf6f13abf51e82f5708e750, Pages514faf72deefbea3b5a655055ef9fbc91db4023f. HTTPS200/Pages built/42개 파일 Git blob bytes 일치. 기존 public-data SHA256232c5b904f72c4f75f6e63d71e89d1af5bb25d3ce6a2e1a846fa8ed5695e4585 유지. 공개 URL https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/

실제 공개 브라우저 reload 후 CHIPS AI 조사→저장 브리핑 열기: 맥락/바구니 존재, 모델 정보 기본 닫힘, 고정 담당자 검토 전 없음. 2 공급망 조사→같은 CHIPS/마이크론 유지·조사 경로 강조 checkbox·실제 network 존재. 3 대응 정리→actions pane만 표시, 현재 단계 표시. 바구니 열림/닫힘·빈 상태/보고서 안내 및 가로 넘침 없음 확인. 공개 origin의 기존 개인 자료에는 검수 항목을 추가/가져오기하지 않았다. 다섯 전체 시나리오/다운로드는 앞의 격리 미리보기 결과이며 공개 smoke와 구분한다.

AI Worker/키/한도10(IP5)은 기존 배포 그대로이며 이번에 외부 생성/추가 비용을 발생시키지 않았다. 개인 질문·담당자·노트·보고서는 브라우저별 저장이며 다른 PC 자동 동기화 기능으로 주장하지 않는다. 최종 기록 commit은 검증한 실행 코드를 바꾸지 않는다. patches/phase_32.patch는 격리 위치에서 정·역 적용 검증해 로컬에 보관. 필수 구현·검수 잔여 없음.
