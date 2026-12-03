## 2026-12-02 Phase27 품목·이슈 중심 조사 흐름

공개 배포 검수 완료: https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/ · 실행 소스 `0b407b1` / gh-pages `3d18ff6` · built/HTTPS200/공개 파일36개 Git bytes 일치 · 공개 이슈→기업→품목→생키 검수, console errors0. validate0/347 tests OK. 상세는 `docs/supply_chain/PHASE27_ACCEPTANCE.md`, 복구는 `patches/phase_27.patch`.

대표 공식 이슈 5개/원문 10개, 문장별 인용·타임라인·자연스러운 기업 관계도, 지역·산업·품목·상태·유형·평가 검색, 제품/기업 맥락, 기존 날짜를 보존한 월간 달력·관심·메모·ICS를 통합. 이슈 저장·분석 기록·단독/복합 보고서·섹션 순서/포함·차트 선택·미리보기, 공개 HTML/PDF 인쇄/DOCX 차트, 개인 백업/병합 복원 구현. 공개 5HS 교역 캐시 복원; 적재시점 비노출, 운영 DB·개인 조사 미게시.

최종 staged 실행 소스 validate exit0 / 347 tests OK(39.299s). 실제 다운로드·7권역/13산업 회귀·복합 보고서 버전2·보존/롤백은 `docs/supply_chain/PHASE27_ACCEPTANCE.md` 참조. 현재 4단계 EWS 유지, 과거는 현재 경보에서 제외, 근거 부족은 미평가. Figma 기능 대조이며 정밀 픽셀 일치·외부 AI·실시간 경보·HWP·개인 자료 자동 동기화 완료 주장은 하지 않음.

# TASKS — prioritized implementation backlog (audited baseline)

## Phase 00 — baseline and reconciliation
- [x] P00-01 Audit uploaded ZIP, current API routes, SQL migrations, CSV inventory, and baseline tests.
- [x] P00-02 Add AGENTS.md and update .gitignore to stop excluding frontend assets.
- [x] P00-03 Preserve original prototype docs and merge v2 target docs without overwriting existing docs.
- [ ] P00-04 Check actual GitHub HEAD and `git ls-files`; inspect tracked `inputs/`, `.env`, `runtime/`, `web/` before committing.
- [ ] P00-05 Resolve Northern California 22-county vs existing 40-county assumption and Bay9 union; validate FIPS/GIS.
- [ ] P00-06 Produce current-to-target schema map and API request/response fixtures; decide compatibility migrations.

## Phase 01 — data first
- [x] P01-01 Source inventory: license, update cadence, provenance, rate limits and permitted collection method.
- [~] P01-02 Raw file SHA-256 manifest and idempotent import attempts implemented; staging, curated promotion and multi-file batch rollback remain open.
- [ ] P01-03 Expand actual datasets with domain-level QA and source citations.

## Phase 02 — backend/data scale
- [ ] P02-01 Additive SQLite migrations, indexes and evidence status.
- [ ] P02-02 Replace in-memory table filtering with SQL pagination and benchmarks.
- [ ] P02-03 API schema fixtures, search and admin import endpoints.

## Phase 03 — analysis/reports
- [ ] P03-01 3-hop graph and confidence-aware EWS, alternative candidates.
- [ ] P03-02 HTML/PDF/DOCX renderers and test fixtures.

## Phase 04 — UI and QA
- [ ] P04-01 Modern Hybrid design tokens and integrated home dashboard.
- [ ] P04-02 Map boundaries, clustering, draggable network, 7 existing screens.
- [ ] P04-03 Admin console and full browser E2E/visual/load QA.

## Deferred production
- [ ] P07-01 Optional AI adapters, AI report writing.
- [ ] P07-02 Auth/RBAC, scheduled collection and deployment security.

## Phase 01-03 checkpoint
- [x] P01-03a Stage structured raw files with typed validation and row-level rejects.
- [ ] P01-03b Implement source-aware curated promotion and entity reconciliation.
- [ ] P01-03c Acquire and license-check additional real datasets.

## Phase 01-04 checkpoint
- [x] P01-04a Promote accepted staged rows into isolated candidate SQLite store with raw provenance and idempotency.
- [ ] P01-04b Human-reviewed alias mapping and canonical production DB import.
- [ ] P01-04c Actual public data collection and licensing review.
