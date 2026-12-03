# Phase27 — 품목·이슈 중심 조사 흐름

## 구현 범위

Figma 재검토의 기능 요구를 현재 4메뉴 구조에 통합했다. 자연스러운 기업 네트워크와 기업 패널을 유지하고, 홈의 지도 아래에 관련 기업 관계도를 배치했다. 지도 색은 선택 권역을 뜻하며 위험등급으로 사용하지 않는다. 현재 직접 영향의 심각도 근거가 없는 이슈는 미평가다.

- 공식 원문 10개로 구성한 대표 이슈 5개: 보잉 IAM 파업 종료, FAA 737-9 과거 검사, Micron 아이다호 증설·전력 계획, CHIPS 가드레일, FDA 식품 추적 집행 기준.
- 문장별 인용, 복수 기사, 시간 흐름, 적용 범위, 관련 품목·기업, 공식 관계를 따라가는 조사 경로. 과거 영향·현재 경보·기업 관계는 별도 의미로 표시한다.
- 지역·산업·품목·상태·유형·위험 평가와 키워드 검색. North CA 선택의 Bay9 포함은 표시/검색에만 사용하며 중복 통계를 합산하지 않는다.
- 품목의 정책·기업·국가 흐름·한국 측 공식 조사 링크, 회사의 조사 맥락·관련 이슈·SEC 검색 링크.
- 기존 정책 날짜를 보존한 월간 달력과 목록, 관심 일정, 개인 메모, ICS, 가까운 관심 일정의 홈 안내.
- 이슈 저장·근거 정리·후속 조사 링크, 기기 내 분석 기록, 단독/복합 보고서, 섹션 포함·순서, 차트 선택, 저장 버전 미리보기. 공개 HTML/PDF 인쇄/DOCX에 선택한 차트 포함. 개인 백업/병합 복원은 기존 동일 ID를 보존한다.
- 기존 hash·기간 검사를 통과한 5개 HS의 미국 수출 상대국 캐시를 공개 빌드에 포함했다. 조회 URL은 제외하며 기업 거래나 한국 전체 수입 의존도로 해석하지 않는다.

## 검수와 보존

첫 격리 검증: `python run.py validate` exit 0, `python -m unittest discover -s tests -v` exit 0, 346 tests / 45.026s. 최종 staged 실행 소스 검증: validate exit 0, unittest exit 0, 347 tests / 39.299s. 테스트 mirror·실제 staged bytes 일치를 별도로 확인했다. 운영 SQLite는 읽기 및 온라인 백업만 수행하고 CLI 검증은 별도 mirror에서 실행했다. 로그의 stdout/stderr는 `runtime/phase27_20261202/`에 보존한다.

실제 브라우저: 로컬 이슈→기업 패널→품목, 정적 공개 빌드의 7권역 필터·13산업 네트워크, 제품 생키, 앵커 이동, 이슈 저장·보고서, 미리보기, HTML/DOCX/ICS 다운로드, 달력 메모·관심 저장, 개인 JSON 백업/복원을 확인했다. 1440px 및 390px 반응형 검수에서 문서 가로 넘침 없음. DOCX ZIP/XML 정상·PNG 2개, HTML SVG 2개, ICS 7개 일정을 실제 다운로드 파일에서 확인했다.

회귀 중 빠른 지역 변경에서 Leaflet 줌 전환의 삭제된 map pane 접근 오류를 발견했다. 홈 지도 전환 애니메이션을 비활성화한 뒤 7권역을 빠르게 재선택했으며 새 오류는 0건이었다. 복합 보고서는 실제로 섹션 순서를 바꾸고 본문/차트를 제외한 뒤 버전 2 저장까지 확인했다. 초기 정적 preview를 `/` base로 빌드한 시도는 base-path 검증에 의해 거부되었으며 프로젝트 하위 경로로 정상 빌드했다. 테스트 실패를 숨기거나 운영 데이터를 fixture로 대체하지 않았다.

## 출처와 한계

신규 dossier의 provenance는 `data/issue_dossiers.json`의 기사 URL·발행기관·공표일·문장별 source_ids다. 공식 웹 내용 검토와 원문 파일 다운로드/hash 보유를 구분하며 새 원문 hash를 주장하지 않는다. 이슈 간 연결·산업 참고 링크는 피해 또는 기업별 규정 적용 판정이 아니다. FDA의 2028-07-20은 의회 지시에 따른 집행 금지 기준이며 준수일 연장은 FAQ상 제안으로 구분한다. Micron 40MW는 2022년 발표 계획으로 가동 완료나 현재 공급량이 아니다.

Figma의 3개 보이는 페이지·25개 댓글과 2개 답글을 재검토한 기능 해석에 따라 구현했다. Figma API의 정밀 디자인 추출은 권한 제한으로 수행하지 못했으므로 픽셀 일치나 숨은 레이어/버전 전체 검증을 주장하지 않는다. 외부 LLM·자동 법률 판단·실시간 피해 예측·OS/메일 알림·클라우드 개인 노트 동기화·네이티브 HWP·자동 번역은 제공 범위가 아니다. 공개 PDF는 브라우저 인쇄/저장이다. 자료 적재시점은 화면에 표시하지 않는다.

## 복구

작업 전 bytes/hash는 `runtime/phase27_20261202/before/` 및 `baseline.json`. `patches/phase_27.patch`는 이번 변경만 저장하며 원래 dirty 문서나 기존 ZIP·patch는 포함해 되돌리지 않는다. 공개 배포 롤백은 이전 gh-pages tree를 새 commit으로 배포하고 source도 이번 hunks만 되돌린다. 강제 push/reset은 사용하지 않는다.

## 공개 배포 확인

- 공개 URL: https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/
- 실행 소스: `0b407b14715a10aa7de0136d922bd790ed6f4f60` (`codex/supply-chain-workspace`)
- Pages artifact: `3d18ff61e59b7d34e52aab612b4096e89a86fadd` (`gh-pages`), GitHub build `built`, 익명 HTTPS 200.
- 공개 파일 36개 전부 해당 Git blob과 bytes 일치. public-data SHA256 `b840f2a7b90fd8eed786cbf3137e6b7929e5e4ea376438601ba84a1f86db2235`.
- 실제 공개 화면에서 홈→보잉 이슈→관계도의 보잉 기업 패널→품목→국가 흐름·앵커 이동 확인, console errors 0. 로컬 API의 이슈 5개와 과거 영향 인용도 재확인.
- 최초 배포 활성화 재요청은 HTTP409 `GitHub Pages is already enabled`를 반환했다. 기존 gh-pages 설정을 유지한 자동 빌드가 정상 완료된 것으로 별도 확인했다.
- 복구용 `patches/phase_27.patch` 정·역 적용 검증 완료. 개인 DB/env/원문 캐시·개인 조사 메모는 배포하지 않았고 기존 dirty 변경은 보존했다.
