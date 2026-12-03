## 2026-12-02 Phase27 품목·이슈 중심 조사 흐름

공개 배포 검수 완료: https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/ · 실행 소스 `0b407b1` / gh-pages `3d18ff6` · built/HTTPS200/공개 파일36개 Git bytes 일치 · 공개 이슈→기업→품목→생키 검수, console errors0. validate0/347 tests OK. 상세는 `docs/supply_chain/PHASE27_ACCEPTANCE.md`, 복구는 `patches/phase_27.patch`.

대표 공식 이슈 5개/원문 10개, 문장별 인용·타임라인·자연스러운 기업 관계도, 지역·산업·품목·상태·유형·평가 검색, 제품/기업 맥락, 기존 날짜를 보존한 월간 달력·관심·메모·ICS를 통합. 이슈 저장·분석 기록·단독/복합 보고서·섹션 순서/포함·차트 선택·미리보기, 공개 HTML/PDF 인쇄/DOCX 차트, 개인 백업/병합 복원 구현. 공개 5HS 교역 캐시 복원; 적재시점 비노출, 운영 DB·개인 조사 미게시.

최종 staged 실행 소스 validate exit0 / 347 tests OK(39.299s). 실제 다운로드·7권역/13산업 회귀·복합 보고서 버전2·보존/롤백은 `docs/supply_chain/PHASE27_ACCEPTANCE.md` 참조. 현재 4단계 EWS 유지, 과거는 현재 경보에서 제외, 근거 부족은 미평가. Figma 기능 대조이며 정밀 픽셀 일치·외부 AI·실시간 경보·HWP·개인 자료 자동 동기화 완료 주장은 하지 않음.

# PROGRESS — actual status

## Snapshot date: 2026-11-19
- Starting point: uploaded `KOTRA_final(1).zip`, not a verified live GitHub checkout.
- Existing Python/SQLite/Vanilla JS prototype, 27 data CSV files, SQL migrations, tests, and local UI **already exist**.
- Baseline `python run.py validate`: passed (`errors: []`, `valid: true`).
- Baseline `python -m unittest discover -s tests -v`: 10 tests passed.
- v2 specification docs merged into `docs/` without overwriting original docs.
- New: `AGENTS.md`, `CURRENT_STATE_AUDIT.md`, `GAP_ANALYSIS.md`, updated `TASKS.md`, updated `.gitignore`.
- **Not yet done:** GitHub commit/push, live browser QA, external data collection, code refactoring, actual schema migration, 22-county geography resolution.

## Next task
P00-04: compare this patch with GitHub working tree; check tracked files and sensitive material. Then P00-05 geography reconciliation before new regional aggregations.

## Verification commands
`python run.py validate`
`python -m unittest discover -s tests -v`
`git status`
`git ls-files web inputs runtime`

## Phase 01-01 — offline inventory tooling
- Added `scripts/audit_sources.py`, read-only catalog/CSV inventory and SHA-256 summary.
- Added `tests/test_source_audit.py` and `docs/PHASE_01_SOURCE_INVENTORY.md`.
- No new external datasets collected; licensing and endpoint availability not verified.
- P00-04/05/06 remain open; next P01-02 is idempotent ingestion manifest.

## Phase 01-02 — raw file importer
- Added `ingest/raw_import.py`, offline SHA-256 content-addressed raw file importer with SQLite provenance manifest.
- Added `tests/test_raw_import.py` and `docs/PHASE_01_RAW_INGEST.md`.
- Production DB, curated CSVs and existing APIs are unchanged.
- No external dataset collected and no AI integration added.
- Next: staging normalization and controlled curated promotion.

## Phase 01-03 — offline structured staging
- Added `ingest/staging.py` for CSV/JSON/JSONL schema validation, row-level errors, and idempotent staging batches.
- Added `tests/test_staging.py` and `docs/PHASE_01_STAGING.md`.
- No production DB changes and no new external data collection. Curated promotion remains deferred.

## Phase 01-04 — candidate promotion
- Added `ingest/curate.py`, candidate entity/observation tables in isolated `runtime/candidates.sqlite`, and regression tests.
- Production `runtime/kotra.sqlite` and curated CSVs are unchanged.
- Next: reviewed alias mapping and real dataset acquisition.
