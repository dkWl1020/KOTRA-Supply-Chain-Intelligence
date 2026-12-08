# Phase31 공개 AI 신뢰성·읽기 개선

> 최종 상태: 외부 실제 답변·인용 검수 성공, 한도10복원 및 공개 UI 반영/push 완료. 아래 승인 대기 기록은 완료 전 체크포인트이며 최종 결과가 우선한다.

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

## 승인 후 실제 외부 검수·최종 공개 배포

사용자가 전역10→13 임시 변경을 명시 승인했다. 기존 namespace·카운터·IP5를 유지한 동일 Worker를13으로 배포(version b5905ed1-07fd-4d16-9e9f-c6a8d961394a), 기존 외부 Linux 검수 job을 실행했다. 승인된 추가3회 중 실제 provider 생성은1회만 사용했고 성공 후 추가 생성은 하지 않았다.

외부 Azure Ubuntu job **147739414342**: 공개 HTTPS capabilities→reader session→새 CHIPS 질문→Gemini3.5 Flash-Lite 실제 답변→claim/action별 공식 인용ID 연결 검사→관리경로404가 모두 통과했다.11.35초, analysis RA-9c5b4ef55fee6dac4eeb4067. 키·개인 로컬 DB·localhost가 없는 별도 컴퓨터에서 실행했다. 기존 smoke 스크립트 실행 commit은8f50776이며 스크립트 bytes는 현재와 동일, 실제 대상 Worker는source a33c94c/evidence hash 일치 상태다. 실제 답변 수신과 인용ID 연결 검증이며 모든 자연어 문장의 독립적 진실성·법률 적용 보증으로 과장하지 않는다.

근거: https://github.com/dkWl1020/KOTRA-Supply-Chain-Intelligence/actions/runs/48060927485 (성공job147739414342), runtime/phase31_20261208/external_success.log. 요청 간소화 뒤 실제 성공은 확인했지만 이전 Google503의 서비스 내부 원인을 단정하거나 향후503이 영구히 없다고 주장하지 않는다. 확인된 코드 결함은400/403/404 등의 잘못된503변환이며 수정 완료.

성공 즉시 전역 한도를10으로 복원(version **6e0ad3f1-5489-4cd5-9ed0-c4412877aba0**). 실제 capabilities daily_call_limit10/configuredtrue/source a33c94c 확인. IP5·기존 사용량 유지, counter초기화/다른 경로 우회 없음. 복원 후 공개 브라우저의 valid 질문은 **오늘의 공개 AI 질문 한도**429를 안내했고 저장 Gemini 브리핑은 계속 표시됐다. 이는503 재발이 아니다. 현재 당일 검수 사용량이10을 초과하므로 UTC다음날00:00(로스앤젤레스12월8일16:00)에 새 질문이 가능하다. 승인받은 남은2회는 사용하지 않았다.

실행 source **a33c94c4c9a2e2b10ce930a417f4d41460e4fd25**, Pages **f29278e766f164a86c162cac6d637f0d34dfa5aa**. 기존 검토된 public-data snapshot hash232c5b904f72c4f75f6e63d71e89d1af5bb25d3ce6a2e1a846fa8ed5695e4585를 재사용하고 검증한 UI2개만 overlay했다. 새 데이터 수집·개인 DB 사용 없음. Pages built/익명HTTPS200/공개40개 파일 전체 Git blob bytes 일치. 공개 URL https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/

실제 공개 화면 reload: 새 파랑·청록 및 앰버 흐름, 분석 기준 문구 없음, 흐름 본문14px/줄간격23.1px.390px에서 문서375px/본문16px, 가로 넘침 없음. 좁은 패널에서 세로 흐름, AI 질문 preset/전송/한도 안내 및 저장 브리핑 유지 확인. 단위 테스트와 실제 외부 생성과 공개 브라우저 검수는 분리 기록한다. 비밀키·개인 질문·개인 DB는 공개 artifact/검토 commit에 없음.

최종 문서 기록 commit은 실행 소스를 바꾸지 않는다. patch 정·역 적용 검증과 기존 dirty 파일 보존, source 및 gh-pages normal push. 남은 필수 구현/검수 없음; Google제공자 가용성과 일일 한도는 운영 제약이다.
