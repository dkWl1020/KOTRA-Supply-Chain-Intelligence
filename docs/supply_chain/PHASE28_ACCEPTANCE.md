# Phase28 — 관계도·리스크·대응 검수 기록

## 구현 및 자료 범위

기준 source `deac6ef`에서 시작. 기존 변경과 운영 core/facility DB를 보존했다. 새 외부 의존성은 없다. 2026-12-07 사용자 후속 지시로 외부 AI 계정·키·모델 연결/실제 호출은 추후 작업으로 보류했다. [Gemini 무료 API 검토](GEMINI_CONNECTION_OPTIONS_20261207.md)는 공식 가격·한도·약관 확인이며 계정 할당량이나 무료 무제한 서비스를 보장하지 않는다.

- 홈·이슈 미니 관계도의 SVG `[object Object]` 오류를 실제 `.path` 사용으로 복구. 직접 관계부터 펼치고 주변 관계 확장, 병렬 곡선·방향 화살표·계획 점선·제품 라벨·투명 hit 경로를 제공한다.
- 기업 호버/포커스 확대, 연결 기업·선 강조, 설명 팝오버, 근거 원문, 기업 상세·재탐색. 전체 공급망 탐색에도 호버 설명을 연결했다. ESC·포커스·터치 진입과 내부 스크롤을 검수한다.
- 대표 이슈 8개, 공식 source ID 27개, 대응 19개. 기존 5개를 갱신하고 BIS 원격 접근, FAA 제조사/공급사 감독 감사, 특정 737 검사 이슈를 보충했다. 보잉 과거 사건·Micron 전력 승인·FDA 집행/준수일 제안의 범위와 시점을 구분했다.
- 공식 지침 / 조건에 해당할 때 의무 / 조사 권고를 분리하고 적용 조건·확인 URL·인용을 연결했다. 규정이나 감사만으로 회사 위반·생산 중단·현재 피해를 확정하지 않는다.
- `/issues` 리스크·대응 데스크와 상세의 근거/연결·대처/추적·AI 조사 영역. 개인 담당자·기한·상태·메모, 내 추적 목록, 대응 JSON, 개인 백업 병합을 제공한다. 지역 밖·전국 정책을 조사 맥락으로 포함하며 지역 피해 통계로 합산하지 않는다.
- 분석 ID/기준일/입력 hash·출처·가정 구분을 가진 읽기 모델과 고정된 리스크·대응 보고서 스냅샷. 명시적인 현재 근거 갱신은 메모/태그와 이전 보고서를 보존한다.
- 별도 로컬 AI job store(schema v1), 큐·중복 캐시·일일 호출 상한·재시작 실패 처리, 구조화 응답·대상/인용 검증을 구현했다. transport는 기존 OpenAI 방식이며 Gemini transport는 미구현. mock 검증을 live AI 성공으로 표시하지 않는다. 모델·키·상한이 없으면 요청하지 않고 공개본은 정적 공식 근거 분석으로 작동한다.
- 수집 helper는 공식 source ID의 원문 bytes/hash를 별도 보존하고 변경 후보만 만든다. 403/429에서 중지하며 새 사실·경보를 자동 승격하지 않는다. 자동 스케줄러나 24시간 수집 서비스가 가동됐다는 주장은 하지 않는다.

## 출처 및 현재성

`data/issue_dossiers.json`의 source URL·발행/효력/관찰일·claim/action source_ids가 기준이다. 산업별 원문 조사 결과는 ignored `runtime/phase28_20261207/semiconductor_research.json`, `aerospace_food_research.json`. 공식 웹/문서 viewer/PDF 텍스트 검토와 원본 다운로드를 구분했다. NIST 가드레일 FAQ 한 건은 collector로 실제 bytes를 별도 보존했다(SHA256 `39df713c0123c98b807193b9c2513a65251fa9b5f26a05752bc2903baa4aeaca`). 나머지 모두의 원본 파일을 다운로드·hash 보유했다고 주장하지 않는다.

범위는 반도체/항공 중심 대표 이슈와 식품 추적 지침이다. 모든 산업의 현재 리스크 수집 완료가 아니다. 미평가를 정상으로 바꾸거나 그래프 Hop/차수·국가 교역을 회사별 피해 확률/조달 비중으로 사용하지 않는다. 현재 직접 피해의 심각도를 입증할 운영 자료가 없어 위험 수준/점수는 null이며, 관계는 조사 연결로 표시한다.

## 검증 기록

초기 전체 mirror 검증: validate exit0 / unittest exit0, 358 tests / 68.919s. 이후 명시적 snapshot 갱신/메모 보존 시험을 보강했으며 최종 staged 실행 소스 검증은 아래 배포 기록과 ignored 로그에서 별도로 기록한다. CLI는 운영 DB 대신 온라인 백업을 둔 source mirror에서 실행한다. stdout/stderr/exit를 모두 보존한다.

초기 화면 검수에서 risk GET endpoint가 기존 supply-chain fallback 뒤에 있어 404가 되는 문제를 발견해 순서를 수정했고 HTTP 회귀 시험을 추가했다. 홈의 현재 이슈 링크와 그래프 대상이 달랐던 결합 오류도 featured 변수를 공유해 수정했다. SVG geometry의 `getTotalLength()`는 브라우저 자동화 읽기 표면에 노출되지 않아 d 값/실제 bounds/스크린샷으로 대체하며 그 수치를 측정했다고 주장하지 않는다.

Node 경로/키보드 대상 검사, 과거/미평가/품목 불일치/미래 관계 반례, 공식 대응 조건·인용, AI 잘못된 ID·교차 인용·키 없음·형식·예산·중복·재시작, collector 버전 보존·차단 중단, 개인 메모/이전 보고서 보존을 검사한다. 실제 화면 검수는 로컬·정적 preview·배포본을 구분한다. `runtime/phase28_20261207/`에 최종 결과를 보존한다.

## 배포·복구

검토한 파일만 source branch `codex/supply-chain-workspace`와 정적 artifact `gh-pages`에 normal push한다. 기존 공개 범위 유지. 운영 DB/env·원문 bytes·개인 메모·AI job store를 게시하지 않는다. 적재시점은 UI 비노출이며 사건/분석의 업무 시점은 유지한다. 기존 local 서버는 외부에 노출하지 않는다.

작업 전 bytes/hash는 `runtime/phase28_20261207/before/`와 baseline manifest. 이번 파일/hunks만 담은 `patches/phase_28.patch`를 정·역 적용 검증하고, rollback은 이번 범위만 복구한다. 기존 dirty 파일·ZIP·patch는 reset/삭제하지 않는다.

## 최종 실제 화면 확인

로컬 API 및 공개 정적 preview에서 방향 곡선과 2-Hop 확장 17개 path, 기업 설명/확대, 관계선 제품·계약 원문, 기업 상세(제품·조달·고객·시설) 연결, Esc/닫기 버튼을 확인했다. 모바일 390px에서 홈 문서 폭 375px, 팝업 좌우 26–349.2px로 넘침 없음. 초기 모바일 min-content 넘침은 grid 자식 min-width와 내부 스크롤로 수정했다. 리스크 데스크·공식 적용 조건·개인 담당/상태 저장, 대응 JSON·브리핑 HTML 실제 다운로드와 분석 ID/관계도/대응/시계열/인용 미리보기를 확인했다. 외부 AI 실호출은 사용자 보류로 수행하지 않았다.

최종 staged 실행 소스: Python 3.11, validate exit 0, unittest exit 0 (359 tests, 42.728초). stdout/stderr는 final_validate.log / final_unittest.log, 실행 내용 hash는 tested_code_manifest.json에 보존했다. Node syntax와 Python AST도 통과했다. 공개 사이트 배포 확인은 후속 릴리스 기록으로 구분한다.

## 공개 배포 확인

- 공개 URL: https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/
- 실행 소스: `d379526d2da985d458f429383d0e1c25c4817122` (`codex/supply-chain-workspace`)
- Pages artifact: `c2c615ce6e0b08b428392a765faa984f619714cc` (`gh-pages`), GitHub build `built`, 익명 HTTPS 200.
- 공개 파일 39개 전부 해당 Git blob과 bytes 일치. public-data SHA256 `a6df8d1e421f032a8ef1b7e2a633b56c72314616d0e8aaa21c82fd75e9e2ecc7`.
- 실제 공개 화면: 방향 곡선 3개(비어 있지 않은 d/실제 bounds), 기업 설명과 Esc 닫기, 리스크 데스크 8개, 공식 대응/조건/개인 추적 폼, AI 미연결 상태. 전체 공급망 2-Hop 16개 노드에서 기업 설명→SK하이닉스 기업 상세 연결을 확인했다. 해당 공개 검수 console errors 0.
- 운영 DB/env/원문 캐시·개인 메모·AI job DB는 배포하지 않았다. 로컬 서버를 공개하지 않았다. 사이트는 외부 AI 호출 없이 공식 근거와 조사 연결/대응을 제공한다.
- 소스 push 후 빌드 최초 직접 script 실행은 Python module 검색 경로 오류로 실패했다. `python -m scripts.build_public_site`로 실행해 성공했다. Pages 생성/권한 재설정 없이 기존 배포 경로를 유지했다.
- 복구 패치 `patches/phase_28.patch`는 작업 전 bytes 기준 정·역 적용을 검증했다. 기존 dirty 변경을 보존했다.
