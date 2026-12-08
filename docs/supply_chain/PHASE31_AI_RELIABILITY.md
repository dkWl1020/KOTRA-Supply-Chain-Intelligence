# Phase31 공개 AI 신뢰성·읽기 개선

범위: deploy/public-ai/core.mjs/core.test.mjs/README.md, web/workspace-risk.js/workspace-public-polish.css, tests/test_public_ai.py, 진행 문서. 기존 서버·공개 근거·개인 기록·운영 DB 보존. 새 수집 자료는 공식 Gemini/Cloudflare 문서와 실제 HTTP 진단에 한정. 관계·위험 점수 창작 금지.

검수: provider 상태를 뭉뚱그린503과 실제 Google503 구분, 요청 schema 간소화 전후 비교, 실제 외부 질문·인용·admin거절, 공개 PC/좁은 화면/모바일 줄바꿈·줄간격·색상, 분석 기준 비표시, 필수 격리 validate/unittest, patch 정·역 적용, reviewed source/Pages push.

복구: runtime/phase31_20261208/before 및 baseline hash; scoped phase_31.patch. 기존 dirty 전체 reset/키 출력/운영 DB 업로드 금지. 전역10/IP5기본 유지. 기존 한도 소진 관련 검수용 추가3회는 사용자 답변 전 실행하지 않는다.

가설: claim별 anyOf 가지가 중복된 생성 schema와 중복 source metadata가 요청을 복잡하게 만든다. flat enum과 서버의 엄격한 claim별 인용 검증으로 생성부만 간소화한다. 이 가설은 실제 요청 비교 전 확정 원인으로 보고하지 않는다.

## 구현 및 로컬 검수

- 오류 분류: 기존 코드는 Google400/401/403/404/500도503으로 변환했다. 현재 실제503/429만 해당 상태로 구분하고 나머지는 gateway502와 PROVIDER_HTTP_<상태>_<허용상태>_<허용원인> 코드로 진단한다. 원문 오류 본문·키·질문은 반환/저장하지 않는다. schema/capacity/model 분류는 고정 enum이며 실제503의 원인은 다음 실제 호출 전 미확정이다.
- anyOf 분기를 flat claim/action/source enum으로 단순화. 최종 validateResult는 기존 claim별 source 연결·중복·미등록 ID를 그대로 거부한다. 공식 source metadata를 중복 제거하고 조건부 action_type/applicability/발표·갱신일·원문 위치를 유지한다. CHIPS 근거12400→9646bytes, schema2649→1135bytes.
- 색상: 밝은 파랑 primary, 연한 파랑·청록·앰버의 역할별 강조와 흰색 표면. 줄간격1.65~1.7, 한국어 어절 보존, 실제 분석 패널 너비780px 이하에서 세로 흐름으로 전환. 분석 기준과 내부 분석ID는 화면에서 제거하며 내부 provenance/as_of는 보존.
- 실제 정적 미리보기:718px에서 문서703px/flow block,1440px에서 문서1425px/flow flex 및 흐름1087px,390px에서 문서375px/14px 흐름 본문23.1px 줄간격. 분석 기준 문구 비표시. 최종 모바일 상태 안내도 큰 박스 대신 작은 행으로 줄였다. 공개 반영 전 local preview 검수이며 public release로 주장하지 않는다.
- 운영 core DB 온라인 백업+integrity_check를 완료한 격리 mirror에서 validate0/unittest0 **371 tests OK(41.269초)**, Node12 계약과 Python AST/JS구문 통과. 첫 검증은371개가 통과했지만 검증 도중 추가한 진단 코드 때문에 source 일치 gate가 실패해, 정확한 최신 staged source로 재실행 후 통과했다. stdout/stderr/exit/hash는 runtime/phase31_20261208/final_* 및 tested_code_manifest.json.
- 실제 공개 생성/외부 인용 검수와 최종push는 아직 완료 전. 현재 전역10/IP5 한도를 유지한다. 당일 검수3회 추가(전역10→13 후 복원)는 사용자 답변 전 실행하지 않는다. 과거 자동 승인 거절을 다른 경로의 호출/counter초기화로 우회하지 않는다.

공식 참고: https://aistudio.google.com/docs/structured-output / https://aistudio.google.com/docs/interactions-overview / https://docs.cloud.google.com/gemini-enterprise-agent-platform/reference/models/api-errors . Interactions는 store=false로 stateless 사용 가능하지만 현재는 기존 generateContent 요청을 간소화했으며 자동 API/model fallback을 추가하지 않았다.
