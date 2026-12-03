# Phase27 품목·이슈 중심 조사 흐름 구현 계약

사용자 승인: Figma 재검토의 충돌을 판단하고 제안 순서로 실제 수정·검수·push·공개 배포까지 수행. 구현은 승인된 텍스트 요구와 현재 기능을 기준으로 한다. Figma 파일/댓글은 읽기 전용으로 유지하고 개인 조사 자료와 운영 DB는 공개하지 않는다. 적재시점은 표시하지 않는다.

## 결정

- 기존 4단계 EWS(normal/watch/caution/alert)를 유지한다. 미평가는 별도 null이며 정상으로 대체하지 않는다. 위험도·근거 신뢰·노출 연결·사건 상태는 별도다. 과거 사건은 현재 경보에서 제외한다.
- 4메뉴를 유지하고 품목·이슈·일정은 연결된 하위 경로로 제공한다. 자연스러운 기업 네트워크/빠른 기업 패널을 유지한다. 초기 wireframe의 격자 외형을 복제하지 않고 화면 밀도에 맞는 지도·타임라인·흐름을 사용한다.
- 검색은 지역/품목/기업/이슈에서 시작 가능하며 필터는 결합한다. 외부 지역 사건을 공급망 맥락으로 조사하는 것과 실제 피해를 구분한다.
- 공식 기사와 이슈 dossier를 분리하고 사실·해석·사용자 메모와 인용을 구분한다. 관계 경로는 영향 확정이 아니다. 출처 없는 피해·기업·시설·좌표를 생성하지 않는다.
- 공개 배포는 기존 GitHub Pages static read model. 브라우저 메모·관심 일정·분석 기록은 개인 기기에 유지하고 백업/가져오기를 제공한다. 실제 외부 AI가 연결되지 않은 상태를 AI 추론 완료처럼 표현하지 않는다. 근거 정리·관련 경로·후속 조사와 보고서는 사용 가능하게 구현한다.
- 일정 알림은 앱 내 관심 일정과 표준 ICS 출력. OS/메일/외부 계정 권한을 임의로 요청하거나 발송하지 않는다. 보고서 기본 형식은 기존 HTML/PDF/DOCX이며 공개본도 동일한 선택 근거·순서·시각화를 유지한다. HWP 바이너리 생성이나 영어 번역 품질을 근거 없이 주장하지 않는다.

## 허용 파일

새 `api/investigation.py`, `data/issue_dossiers.json`, 관련 schema/tests, `web/workspace-investigation*.js/.css`, 기존 server/research/report/doc exporter 및 workspace router·home/product/calendar/company/research/analysis·public runtime/model·build script의 통합 hunks, docs/진행 기록/phase27 patch. 기존 dirty 문서·코드·ZIP/원문은 보존한다. 불필요한 리팩터링·새 프로젝트·새 운영 DB 스키마는 하지 않는다.

## 순서와 수락

1. 기사↔이슈·타임라인·근거·분류 계약: 다중 공식 출처, 링크 유효성/ID, 미검증·과거·예정 분리 검사.
2. 대표 품목에서 정책·수급/국가 흐름·공급 관계·한국 연결 및 실제 이슈 이동. 단위/기간/모집단 유지, 없는 값은 추정하지 않음.
3. 홈 내부/외부 조사 연결과 지도·이슈 필터. 7권역/13산업, NorthCA/Bay9/CA 중복 금지.
4. 기업 패널의 품목·이슈 맥락과 관계도 재탐색. 닫기·뒤로가기·모바일 검수.
5. 월간/목록 일정·날짜 종류·관심 필터·ICS·앱 내 알림. 날짜/시간대/escaping 검사.
6. 선택 근거 분석·후속 조사·단독/복합 보고서·섹션 순서/포함·미리보기·형식 출력. 필터/원문/사실·해석 상태 보존.
7. 전 권역·산업 회귀 및 실제 공개 화면 검수. 정확한 validate/unittest는 source mirror+core DB 온라인 백업에서 stdout/stderr/exit 기록. Python/JS 구문, 개인정보 제외 export, 공개 URL/asset/hash 검증은 별도 gate.

## 출처·보존·배포

기존 CSV/reference/cache를 우선 사용하고 부족한 대표 이슈의 공식 원문만 검토한다. web 검토와 다운로드·hash 보유를 구분한다. 연구 위임은 Sites 스킬의 bounded research 지시에 따라 공식 출처 조사만 수행하며 구현/배포는 소유 agent가 담당한다. 운영 DB 쓰기 대신 읽기 모델·참조 JSON을 추가한다. 검수 연구 저장은 별도 QA store에서 수행한다.

시작 전 bytes/hash와 Git 상태는 `runtime/phase27_20261202/before/`, `baseline.json`, `git_status.txt`. `patches/phase_27.patch`는 이번 hunks만 저장하고 정·역 적용 대조한다. rollback은 해당 manifest만 복구하며 원래 dirty 파일 전체를 Git HEAD로 되돌리지 않는다. source branch와 gh-pages artifact를 각각 normal commit/push하고 main/develop 및 이전 patch는 보존한다.
