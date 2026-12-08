# Phase30 — 공개 AI 질문·리스크 시각화·타이포그래피

2026-12-08 사용자 승인: Cloudflare Workers 공개 AI 서버, 다른 컴퓨터의 자유 질문, 이전503실패3건 재처리, 전체 글씨·리스크 강조 개선, 실제 검수 및 push. 기존 로컬 서버를 외부에 노출하지 않는다.

허용 파일: deploy/public-ai의 격리된 읽기 전용 AI gateway·설정/시험, 공개 evidence 빌드/배포 helper, 기존 public runtime/build와 risk UI/네트워크/CSS·공통 타이포 stylesheet, 관련 tests, 진행 문서 및 patches/phase_30.patch. 새 Cloudflare Worker JS runtime과 개발 도구 Wrangler는 Python 앱 의존성과 분리한다. 기존 운영 DB·원문·개인 기록을 업로드하지 않는다.

수락: 서버 전용 Gemini secret, 고정 공식 evidence만 사용, 정확한 CORS allowlist와 단기 익명 reader session, IP별/전역 일일 한도·동시 실행 제한·응답 크기/timeout·인용 검증. 질문/개인 메모를 로그·공개 결과에 저장하지 않는다. Origin을 인증으로 간주하지 않으며 익명 남용도 전역 한도로 제한한다. Worker만 공개하고 local 연구 쓰기 API·DB 경로는 제공하지 않는다. 실패/종료/근거 부족을 위험 점수로 창작하지 않는다.

출처: 기존 공식 이슈·관계·분석과 Google/Cloudflare 공식 API 문서. 실제 Google503 재호출은 이번 사용자 지시에 따른 한정된 재처리이며 새 자동 반복 작업은 만들지 않는다. 무료 프로젝트 설정을 유지하고 유료 업그레이드/서비스 fallback은 하지 않는다.

검증: 합성 gateway 보안/한도/형식/503 시험, 정확한 Python validate/unittest는 core DB 온라인 백업이 있는 격리 mirror, Node 구문·실제 local/public PC·모바일 화면·다운로드·다른 browser context 연결을 구분해 기록한다. 배포 계정 로그인/권한·secret 설정은 완료된 배포물에서 진행한다.

복구: runtime/phase30_20261208/before와 baseline hashes, phase_30 patch 정·역 적용. 기존 dirty 변경 전체 reset 금지. 공개 질문 비활성화는 public 데이터의 API origin 제거 또는 Worker AI_ENABLED=false. API 키·session secret·IP·질문·개인 DB는 Git에 넣지 않는다.

## 구현·검수 체크포인트

- Cloudflare 공식 Wrangler4.171.1을 ignored runtime 도구 디렉터리에 설치. 기존 승인 계정의 Workers Scripts Write로 `dkwl1020-kotra.workers.dev` 하위 도메인을 등록했다. Worker 주소는 `https://kotra-public-risk-ai.dkwl1020-kotra.workers.dev`, SQLite Durable Object namespace 생성/기본 배포 완료. 초기 배포는 `AI_ENABLED=false`였다. 이후 명시 승인 후 Secrets 등록 및 true 배포 완료.
- 최초 OAuth 요청은 로그인 도중 만료됐다. 새 요청의 Account & Billing 그룹을 펼쳐 실제 권한이 Account Read뿐임을 확인했다. 사용자 승인 범위(Account Read / User Read / Background Access / Workers Scripts Write)로 연결 완료, 결제 수정/도메인 관리 권한 미요청. 그룹명에 대한 자동 승인 검토 거절은 세부 권한 근거 확인 후 해소했다.
- Gemini 키 및 새 세션키를 Cloudflare Secrets에 등록하는 명령은 자동 승인 검토가 거절했다. 로컬 비밀키의 특정 외부 대상 전송 승인이 필요하다는 이유이며, 이후 사용자가 해당 Worker Secrets 등록을 명시 승인해 공식 stdin 방식으로2개 등록했다. 임의 우회·프런트엔드 삽입·Git 등록을 하지 않는다.
- 이전503 세 건(FAA 공급사 감독/737-9 과거 검사/보잉 과거 파업) 모두 실제 재처리 성공. 초기 FAA 재요청503을 보존하고 이후 한정된 추가 확인으로 복구, runtime/risk_ai_briefings.json에 검증된8건 보존. 유지보수 subprocess에서만 기존9건+요청한3건(12), 추가FAA1건(13)의 여유를 주었으며 영구 설정/유료 계정 설정은 변경하지 않았다. 키·개인 메모·원문 DB는 게시하지 않는다.
- reader 세션15분, 전역10/UTC일·네트워크5/일·동시2 요청, 세션 발급20/네트워크/일·1000/일. 단일 SQLite-backed Durable Object의 트랜잭션 counter·lease로 제한한다. IP 원문·질문·답변을 앱 저장소에 기록하지 않는다. CORS를 사용자 신원 인증으로 간주하지 않는다. Google의 실제 결제 등급 강제나 개별 로그인 계정의 RBAC를 구현했다는 주장은 하지 않는다.
- 공식 evidence snapshot만 별도 artifact에 번들. schema·claim/action 인용·hash 검증, 응답 크기와 시간 제한, 차단/잘림/429/503 명시 오류. 공개 Pages adapter는 단기 reader 세션을 받아 동기 완료 결과를 표시하고 로컬 작업 poll 흐름도 유지한다. 새 `--ai-origin` 빌드 옵션은 HTTPS workers.dev 주소만 허용한다.
- 독립된 외부 Linux runner에서 공개 HTTPS 세션→실제 Gemini 답변→인용→관리 경로 거절을 검사하는 scoped GitHub Actions 테스트를 준비했다. 아직 실행 전이며 다른 컴퓨터 검수 완료로 주장하지 않는다. Actions에는 개인 API 키를 넣지 않는다.
- 저채도 흰색/옅은 회색·슬레이트/차분한 녹회색, 공통 본문/제목/보조 글씨 위계. 현재 점검 이슈 강조 및 근거→공급망 대조→조건별 대응 흐름. 위험 점수·피해 전파를 창작하지 않는다. 모바일 dossier의 grid min-content 넘침(390px에서 문서626px)을 min-width 보완 후 문서375px로 수정했다. AI 탭도375px 유지, 대응 탭 진입 확인. 실제 PC1440px 확인, 본문16px(방문자 설정 유지), 모바일 주요 제목29px/분석22.4px/소제목16.8px.
- 로컬 탭의 중단된 초기 로딩에서 scPanelMap ReferenceError1건을 관찰했다. 정적 JS3개 HTTP200·파일 bytes 일치 확인, 새로고침 후 정상 초기화·이슈/AI 탭 동작. 해당 과거 console 항목을 현재 흐름 오류0으로 섞어 보고하지 않는다.
- 정확한 staged source 격리 검증: validate exit0 / unittest exit0 **370 tests OK(65.522초)**. Node gateway 보안 계약9개 포함, Python AST/JS·MJS syntax 통과. stdout/stderr/exit 및 실행 소스 hash는 final_validate.log / final_unittest.log / push_verification.json / tested_code_manifest.json. 운영 core DB 온라인 백업을 쓰는 mirror이며 운영 DB에 fixture를 넣지 않았다.

## 최초 체크포인트 당시 후속 순서 (아래 최신 상태 우선)

1. 현재 .env의 GEMINI_API_KEY와 새 SESSION_SECRET을 해당 Worker의 encrypted Secrets에 등록하는 명시 승인 확인. 표준입력으로 공식 Wrangler secret bulk 실행, 값 출력/기록 금지.
2. 최종 source artifact 재생성, AI_ENABLED=true로 배포. capabilities configured=true/Origin/거절 경로 확인. 소규모 실제 질문과 원문 인용 검증.
3. 준비한 commit/배포 helper를 Phase30 경로로 갱신, source push로 외부 Linux smoke 실행. Pages exporter에 위 Worker origin을 넣고 정적 gh-pages 배포, public artifact whitelist/hash/비밀키 제외 확인.
4. 실제 공개 UI 질문·결과·다운로드, 로컬 서버 중단 상태의 공개 연결, 외부 runner 결과 확인. 실행 source SHA와 Worker source metadata·Pages publication.json 대조.
5. 진행 문서의 승인 대기/미검수 문장을 실제 결과로 최신화, phase_30 patch 정·역 적용 검증, 검토 파일만 normal push. 기존 dirty 변경 보존.

## 2026-12-08 공개 활성화 후 실제 검증

- 사용자 승인에 따라 GEMINI_API_KEY와 새 SESSION_SECRET 등록 완료. 키는 stdout/파일/Git에 기록하지 않았으며 공식 Wrangler stdin만 사용했다.
- 공개 capabilities/session 성공, 생성은 최초 TypeError와 이후45초/90초 provider timeout을 기록했다. Cloudflare2026-12-08 호환 날짜에서 redirect:error는 fetch_redirect_error flag가 필요해 추가했다(공식 문서 https://developers.cloudflare.com/workers/runtime-apis/request/). 실제 응답 정상 완료는 아직 확인 전이다.
- IP 일일 한도5→8 완화 시도는 자동 승인 검토에서 남용·비용 위험 증가로 거절됐다. 명령은 실행되지 않았으며 기존 전역10/IP5 한도를 그대로 유지한다. 한도 우회나 counter 초기화 없이 외부 검수 결과를 확인한다.
- 공개 생성90초 timeout, 브라우저105초/검수115초, 동시 실행 lease120초. 실패도 한도 소진, 자동 재시도 없음. 실제 원인 추적은 안전한 단계·예외종류 코드만 반환하며 키/질문/Google 응답본문은 노출하지 않는다.
- 리스크 질문4종(적용 조건/공급망 노출/우선 대응/부족한 근거), AI 해석→우선 대응→확인할 사항 순서, 인용 사실 접기. 실제 버튼을 눌러 질문이 채워지고 자동 호출되지 않음을 확인했다. 색감은 흰색·옅은 회색 유지.
- 최신 exact staged mirror validate exit0 /371 tests OK(41.311초), Node gateway9 계약 포함. 운영 DB 온라인 백업 격리, stdout/stderr runtime final logs.

## 최종 공개 배포·실제 검수 결과

현재 공개 URL https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/. 실행 source `154e88ef0192a2578fcf4c5dd51283abba6b064e`, gh-pages `c44418f6e3112b5fe8e96239377d0ac2a4214eb5`, Worker version `f6074c12-bcfd-48c3-b68b-c041b8432ae4`. Worker configured=true/model gemini-3.5-flash-lite/source metadata 일치. Pages built/익명HTTPS200/공개40개 파일 모두 Git blob bytes 일치. 데이터 hash `232c5b904f72c4f75f6e63d71e89d1af5bb25d3ce6a2e1a846fa8ed5695e4585`. Secrets·개인 DB·개인 조사 메모·질문은 공개 artifact에 포함하지 않았다.

완료: 공식 근거 고정 공개 서버·단기 reader 세션·한도/인용검증·브라우저 adapter·8개 저장 브리핑·리스크 중심 질문4종 및 해석→우선대응→후속확인 표시. 본문16px, 흰색/옅은 회색/저채도 유지. 공개 모바일390px에서 문서375px로 가로 넘침 없음. 공개 질문 preset→전송에서 네트워크 일일 한도429 안내 확인. 저장 Gemini 브리핑의 JSON을 실제 다운로드했고 `C:/Users/dkWl1/Downloads/kotra-gemini-analysis (2).json` 존재 확인. 로컬 검수 서버4019 종료 후 공개 페이지 reload/AI 브리핑 표시 정상. 이는 새 질문의 생성 성공과 구분한다.

미완료: 다른 컴퓨터의 **새 질문→검증 통과한 Gemini 결과**. 외부 GitHub Azure Linux runner1차는 실제 응답을 받았으나 인용 불일치로 차단. claim/action별 source ID를 response schema anyOf/enum에 고정하고 중복 사용 금지 지침을 추가, 테스트10개 계약으로 검증을 강화했다. 이후 외부 요청은 Google503 혼잡으로 실패. 마지막job147709353271도503(약9초)이며 기록 `runtime/phase30_20261208/external_final.log`. 단위/모의 성공을 실서버 성공으로 대체하지 않는다. 실행 로그: https://github.com/dkWl1020/KOTRA-Supply-Chain-Intelligence/actions/runs/48060927485

진단 중 Gemini2.5 Flash-Lite를 명시 선택했으나 실제 Google countTokens404는 신규 사용자 제공 종료 및3.5사용을 안내했다. 모델 목록에는2.5가 남아 있어 목록 조회만으로 사용 가능하다고 판정한 가정을 수정했다.3.5 countTokens 입력 검증200, 현재3.5로 복원. 자동 fallback·유료 업그레이드·한도 상향·counter초기화 없음. 임시 모델 설정과 수정 커밋을 삭제/역사 변경하지 않았다.

정확한 소스 격리 mirror validate exit0/unittest exit0 **371 tests OK**(최신 전체45.736초;3.5동일 코드41.521초 검증도 보존). Node gateway10개 계약, Python AST/JS구문 통과. 최종 실행 파일 hash는 tested_code_manifest.json과 일치, 최종 config는 테스트한c2b0c29와 bytes 일치(check_final_code.py). 운영 core DB 온라인 백업 격리, stdout/stderr와 exit는 final 로그/push_verification.json. 운영 데이터/기존 dirty 변경 보존.

자동 승인 검토는 IP 한도5→8 완화를 남용·비용 위험으로 거절했다. 실행되지 않았고5유지. 이후 배포 provenance 불일치 우려도 제기되어 실제stage3개 파일과 테스트hash를 확인한 후 커밋 내용 hash까지 검증해 해소했다. 비밀키 등록은 사용자 명시 승인을 받은 뒤 공식 stdin으로만 수행했다.

### 이어서 실제 생성 검수할 절차

1. 기존 전역10/UTC일·네트워크5/일 한도를 유지한다. 검수 실패도 소진되므로 당일 무한 반복 금지. UTC 다음 날00:00(로스앤젤레스 전날16:00) 이후 새 한도에서 진행 가능. 현재 실제 공개 생성 통과 미확인.
2. capabilities configured/model/source/evidence hash를 읽는다. 공개 snapshot이 바뀌었다면 prepare_public_ai로 해당 공개 데이터만 다시 생성하고 source SHA를 맞춰 배포한다.
3. 외부 Actions의 실패 job 한 번 재실행 또는 다른 컴퓨터에서 `python scripts/check_public_ai.py --api-origin https://kotra-public-risk-ai.dkwl1020-kotra.workers.dev --output runtime/public-ai-smoke.json`. 개인 API 키 불필요. 실제 답변·정확한 인용·admin404까지 통과해야 완료. Google503이면 오류를 보존하고 정상으로 보고하지 않는다.
4. 별도 브라우저/네트워크에서 공개 이슈→AI 조사→적용조건/우선대응 질문→새 답변→원문→JSON 다운로드 확인. 기존 저장 브리핑과 새 생성 결과를 구분한다. 이후 문서 최상단 상태와 검수 증거를 갱신해 reviewed 파일만 push.
5. 비활성화 필요 시 Worker AI_ENABLED=false 또는 Pages의 ai-origin 제거 후 재빌드. 로컬 쓰기 서버 공개/터널링 금지. scoped rollback은 before/hash 및 patches/phase_30.patch 사용, 사용자 dirty 전체 reset 금지.
