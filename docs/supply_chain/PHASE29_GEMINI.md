# Phase29 — Gemini 근거 기반 분석 연결

2026-12-08 사용자 요청으로 이전 AI 보류를 해제하고 Gemini를 연결한다. 비밀키는 채팅·브라우저·Git에 넣지 않는다. 새 외부 Python 의존성 없이 REST API를 사용한다.

허용 파일: risk_ai/jobs/briefings API, 해당 server 경로, risk UI/CSS·public runtime/build, 생성 CLI, .env.example, 관련 tests와 진행 문서, patches/phase_29.patch. 운영 core/facility DB·개인 메모는 변경하지 않는다. 기존 dirty 수정은 보존한다.

수락: Gemini generateContent 구조화 출력, 실제 claim/action 인용 검증, timeout·차단·한도·잘린 응답 처리, 공급자별 캐시 분리, 키 비노출, 공개 근거만 전송, 로컬 질문→결과→다운로드, 공개 사전 생성 브리핑은 원본 hash 일치·검증한 실제 결과만 표시. 실제 호출은 사용자 키 설정 후 소량 수행하며 mock과 구분한다. 현재 GitHub Pages에는 비밀 실행 서버가 없으므로 공개 자유 질문 API를 연결 완료로 표시하지 않는다.

출처: Google 공식 API reference의 generateContent/systemInstruction/responseJsonSchema, 모델·가격·API key 문서(2026-12-08 확인). 기존 공식 issue reference를 입력으로 사용하며 외부 모델에 개인 추적/담당자/노트를 전송하지 않는다. 무료 여부는 Google 프로젝트 결제/할당량에 달려 있으며 코드가 무료 티어를 강제한다고 주장하지 않는다. 자동 유료 fallback/재시도/검색 도구 호출은 없다.

검증: 운영 DB 대신 SQLite 온라인 백업과 격리 소스 mirror에서 정확한 validate/unittest 명령의 stdout/stderr/exit를 기록한다. Python/JS syntax·실제 로컬 및 정적 화면은 별도 확인한다. 외부 키가 없으면 실제 호출 완료를 주장하지 않는다.

복구: runtime/phase29_20261208/before 및 baseline hashes. 이번 변경 파일/hunks만 patches/phase_29.patch로 되돌리며 기존 dirty 파일 전체 reset은 하지 않는다. 생성 결과·AI 작업 DB·원본 응답은 ignored runtime에 보존하고 공개본은 검증한 allowlist 결과만 포함한다.

## 구현과 사용

- `.env`의 `GEMINI_API_KEY`를 서버에서만 읽는다. process env가 파일보다 우선한다. 기본 모델 `gemini-3.5-flash-lite`, 기본 UTC 일일 10회(실패 포함), 최대 대기 5개, 입력 48KB/질문 2000자, 출력 6144 token/500KB, timeout45초. 다른 모델·유료 서비스 자동 fallback은 없다. 키 값은 capabilities/로그/공개 데이터에 포함하지 않는다. Google 프로젝트의 실제 결제 등급은 코드로 판별/강제하지 않는다.
- 로컬 실행: `powershell -NoProfile -File scripts/serve_local.ps1 -Port 8020`, `http://127.0.0.1:8020/issues/ISS-CHIPS-GUARDRAILS`의 ‘AI 조사’. 질문 → 서버 작업 → Gemini → claim/action별 인용 검증 → 검토 전 결과 → AI JSON 다운로드. 담당자·개인 메모는 전송하지 않는다.
- 공개본: 기존 Pages의 ‘리스크·대응 살펴보기’ → 이슈 → ‘AI 조사’에서 사전 생성 Gemini 브리핑을 읽는다. 실행할 수 없는 자유 질문 폼은 숨겼다. 공개 사이트 방문자는 API 키/일일 호출 비용을 공유하지 않는다. 자유 질문의 외부 서버 운영은 이번 정적 배포에 포함하지 않는다.
- 재생성 CLI: `python -m scripts.generate_risk_briefings --public-data runtime/phase29_20261208/release/public-data.json --issue ISS-CHIPS-GUARDRAILS --limit 1`. 검토 공개 데이터만 입력한다. SQLite 작업 store는 schema v1 유지·온라인 백업, JSON 원본은 버전 백업·atomic replace. source snapshot hash/analysis ID/prompt version이 다르면 공개 브리핑을 제외한다. 기존 결과 bytes는 삭제하지 않는다.
- Google REST structured output/systemInstruction/x-goog-api-key, STOP 완료 확인, 안전 차단/잘림/네트워크/HTTP403·429·503 오류를 구분한다. 존재하지 않는 인용 또는 다른 주장에 붙은 인용을 거부한다. 이 검사가 문장 의미의 사실 검증을 대체하지 않는다.

## 관계도 추가 요청

사용자 2026-12-08 첨부 화면의 복잡도 문제를 반영했다. 허용 파일에 workspace-risk-network.js / workspace-network-visuals.js / workspace-supply-chain.js와 관련 시험을 추가했다. 미니 관계도는 선택 기업을 가운데 두고 공급 측·고객 측을 방향성 부채꼴로 배치한다. 기본 직접 관계, 주요 가지 최대9개, 주변 관계는 약하게 표시, 큰 기업명, 기업별 ‘이 기업의 연결 보기’, 전체 관계망 링크 유지. 전체 공급망 기본 깊이는1단계이며 명시적1~3단계 탐색은 보존했다. 그리드/바둑판 셀로 변경하지 않았다.

## 실제 검증·한계

실제 Google 모델 목록 조회에서 기본 모델 사용 가능 확인. 실제 생성 요청9건 중6건 성공/3건 HTTP503 실패(실패 자동 재시도 없음). 성공은 공식 이슈 브리핑5건 및 브라우저 자유 질문1건이며 JSON/citation 검증을 통과했다. 실패: FAA 공급사 감독 감사, 737-9 과거 검사, 보잉 과거 파업. 이3건의 AI 결과는 게시하지 않았다. 해당 이슈의 공식 사실/대응은 계속 제공한다. 일일 상한을 올리거나 성공 문장으로 대체하지 않았다. 모델 응답은 ‘담당자 검토 전’이며 위험 점수·실제 피해·확정 경보로 승격하지 않는다. 전체 산업 리스크의 전수 수집/모델 성능 보증은 아니다.

실제 화면: 로컬 질문/응답/문장별 원문/대응 순서/다운로드 `kotra-gemini-analysis.json`; 정적 공개 브리핑의 자유 질문 폼 비노출·인용·모델 표시; 새 관계도 직접/주변/기업 중심 변경/Esc. 모바일390px에서 문서375px, 팝업 좌우26.8–350px, console errors0.

초기 격리 검증 validate0, 367 tests 중 기존 회사 분석 roundtrip1건 실패. 신규 route 내부 import의 `analyze` 이름이 기존 함수를 가려 HTTP500을 유발한 문제였으며 alias로 수정했다. 최종 정확한 staged source 검증 결과는 후속 기록 및 runtime/phase29_20261208의 stdout/stderr/exit를 따른다. mock/합성 네트워크 시험과 위 live 응답을 구분한다.

공식 참고: https://aistudio.google.com/api-reference/generate-content/generate-content · https://aistudio.google.com/docs/models/gemini-3.5-flash-lite · https://aistudio.google.com/docs/pricing · https://aistudio.google.com/docs/api-key

최종 정확한 staged 실행 소스: Python 3.11, validate exit0 / unittest exit0, **368 tests OK (69.920초)**. Node syntax·Python AST 통과. `final_validate.log`, `final_unittest.log`, `push_verification.json`, `tested_code_manifest.json`에 stdout/stderr/exit·hash 보존. 실제 키가 staged 파일과 공개 데이터에 포함되지 않음을 값 출력 없이 검사했다.

## 공개 배포 확인

공개 URL https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/, source `724eed3f4d62ac88b7c7b47022fef6f4a21567ca`, gh-pages `a728340cf07c1d3bf854e2c1b76fe9c5c8ac9e3c`. GitHub Pages built, 익명 HTTPS200, 공개39개 파일 모두 해당 Git blob bytes 일치. public-data SHA256 `f910fed088ac02354c1d35020a6a3a9a11cce1ca5436a790742294ad8e1e78ec`. 실제 공개 화면에서 새 기업·관계 설명/Esc, Gemini 공식 근거 브리핑·문장별 인용·자유 질문 폼 비노출, AI JSON 다운로드 `kotra-gemini-analysis (1).json` 확인, console errors0. API 키와 개인 DB/질문/메모는 공개 artifact에 포함하지 않았다. 실제 자유 질문은 loopback8020 서버에서 실행하고 공개 Pages에서는 미리 생성한5개 브리핑을 읽는다. 외부 인증 API 서버 배포 완료 주장이 아니다.

복구 패치는 정·역 적용 검증을 통과했다. 소스 branch normal push 및 정적 gh-pages normal push, main/develop 변경 없음. 최종 문서 commit은 실행 소스 변경 없이 배포 증거만 기록한다.
