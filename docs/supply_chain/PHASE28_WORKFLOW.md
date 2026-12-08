# Phase28 — 관계 탐색과 근거 기반 리스크 업무

사용자 승인: 관계도 버그/호버부터 공식 리스크·대응 지침 수집, AI 분석과 화면 통합, 실제 화면 검수 후 push. 기준은 `AI_RISK_IMPLEMENTATION_PLAN_20261207.md` R0~R8이며 구현/실측/미연결 기능을 구분한다. 기존 4메뉴·기업 상세·개인 기록·원문·dirty 변경을 보존한다.

허용 파일: investigation/network UI와 CSS, risk API/analysis adapter·server route, 공식 issue reference와 분석 schema, public runtime/build script, 관련 tests, 작업/검수 문서, patches/phase_28.patch. 새 의존성/운영 DB migration은 우선 피하며 운영 DB 쓰기가 필요하면 온라인 백업·무결성·트랜잭션·idempotency·rollback을 선행한다. 신규 위험/좌표/공급 관계를 창작하지 않는다.

출처: 기존 공식 캐시·기사 디렉터리를 재사용하고 부족한 현재 정책/대응 지침만 공식 원문에서 확인한다. 수집·공표·효력·관찰 시점을 구분하고 적재시점은 UI에 표시하지 않는다. 공식 절차와 분석가의 권고, 직접 영향과 조사 노출, 과거와 현재를 구분한다. Sites 스킬의 bounded research 위임 지시에 따라 산업별 원문 조사만 위임하고 구현/배포는 소유 agent가 수행한다.

수락: 선 d의 객체 문자열화 반례, 모든 표시 선의 실제 길이/방향; hover/focus 확대·설명·주변 연결 강조, edge tooltip/근거·터치/키보드·상태복귀. 공식 대응 지침은 원문·대상 조건·날짜와 연결. 위험 근거/노출 경로/한계/대응/업무 상태가 같은 분석 ID·스냅샷으로 유지. AI schema/citation/ID/상충·과거/인젝션/timeout·키 없음·비용 상한을 검사하고 mock/live를 구분한다. 외부 AI 설정이 없으면 실제 호출 성공으로 표시하지 않는다.

순서: R0 선 복구 → R1 공통 상호작용 → R2 데이터/판단 계약 → R3 공식 자료/대응 보충 → R4 서버 AI adapter/검증 → R5 노출 규칙 → R6 화면/브리핑 → R7 개인 추적/변경 상태 → R8 회귀·공개 배포. 외부 서비스에 필요한 설정은 질문을 남기고 독립 작업을 계속한다. 현재 키/모델은 미설정이며 비밀키를 채팅/프런트/Git에 넣지 않는다.

검증: 정확한 validate/unittest는 source mirror와 core DB 온라인 백업에서 stdout/stderr/exit 보존. Node 구문/모델, 실제 로컬·정적·공개 브라우저 검수, artifact allowlist/개인정보 제외/hash 검사는 별도 gate. Reviewed files만 명시적으로 stage/commit, source branch와 gh-pages normal push, main/develop 불변. 기존 공개 범위 유지.

보존/rollback: `runtime/phase28_20261207/before`, baseline hashes, 시작 Git 상태. 이번 파일/추가 hunks만 복구하며 기존 dirty 파일 전체를 reset하지 않는다. phase28 patch 정·역 적용을 별도 mirror에서 대조한다. 실제 외부 AI/인증 서버 운영은 설정·검증이 갖춰진 범위만 활성화한다.
