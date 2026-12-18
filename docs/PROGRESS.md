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

## 2026-12-16 Dashboard styling pass
Scope limited to web/workspace-investigation.css and this log. Option B search and card styling using the supplied Figma references. Existing investigation data and handlers unchanged. Validation passed and localhost served the updated CSS. Suite ran 347 tests with 7 Census API key errors and 10 skips. Final visual verification pending. Roll back by removing the Prototype dashboard CSS block and this entry.

## 2026-12-16 Dashboard interactions
Scope: web/workspace-investigation.js and .css, web/workspace-analysis.js and this log. Existing catalog, local product pins, issue records and calendar dates only. Added keyword and local evidence modes, searchable product picker, separate related issues, full-width upcoming events and explicit all-region selection. Chrome checks covered DRAM search, question transfer, calendar navigation, filtering and resaving the original two pins, reopening and short-window button visibility. Validation passed. 347 tests ran, 7 missing Census API key errors and 10 skips. Restore the four matching files from runtime/option-b-before2 for local rollback before further edits. No external AI or risk scoring added.

## 2026-12-16 Dashboard navigation and language
Files scoped to web/workspace-investigation.js, web/workspace-investigation.css and this log. Dashboard-only header, basket count, KO/EN control labels, regional counts including historical issues, compact source-linked issues and data-date-based calendar links. Uses existing issue, boundary, research and calendar APIs. No external AI calls or inferred regional ratings. Chrome verified language switching, Oregon navigation and calendar month routing. Final tweaks to picker translations, settings and later-event label passed syntax checks but were not visually rechecked. Nonempty basket badge untested. Validation and JS syntax passed. Unit suite 347 run, 7 missing Census key errors, 10 skipped. Roll back this pass from runtime/option-b-before3 before subsequent edits.

## 2026-12-16 Guided exploration and report workflow
Scope: web/workspace-investigation.js and .css, web/workspace-products.js, web/workspace-research.js, web/public-runtime.js, api/research.py, tests/test_research.py and this log. Catalog, issue and product records drive the guided search and product summary. Basket and new report text use saved snapshots and source links. No database migration or external AI. Browser test on isolated loopback research storage confirmed DRAM search, industry return path, product save, one-item basket, three relationships, four source links, live title preview and saved version 2. Public adapter checked separately with synthetic in-memory data. Export downloads and hosted deployment untested. Fresh local server 8021. JS syntax, validation and 8 research tests passed. Full suite 348 run with 7 missing Census API key errors and 10 skips. To roll back this pass before further edits restore matching files from runtime/option-b-before4 and restart the local server.

## 2026-12-16 Phase 5
Allowed files web/workspace-investigation.js and .css, web/workspace-supply-chain.js and this log. Company drawer distinguishes direct and indirect records, watchlists use browser storage, issue dossier adds related historical records and clearly labeled follow-up guidance. Sources are the existing catalog and issue records. Syntax and validation passed, suite 348 with 7 Census credential errors and 10 skips. Rollback from runtime/option-b-before5.

## 2026-12-16 Phase 6
Files web/workspace-investigation.js and .css and this log. Existing calendar and issue data supply monthly and list views, filter controls, local watchlist, individual and filtered ICS downloads. Missing region and risk ratings remain unspecified. Validation passed. 348 tests ran with 7 missing Census key errors and 10 skips. Restore matching files from runtime/option-b-before6 for rollback.

## 2026-12-16 Phase 7
Files web/workspace-research.js and web/workspace-investigation.css. Saved-version export menu for HTML, DOCX, JSON and browser PDF printing, draggable sections and existing keyboard controls. Uses stored report data. Validation and public adapter fixture passed. 348 tests ran, 7 missing Census key errors and 10 skipped. Restore these files from runtime/option-b-before7.

## 2026-12-16 Phase 8
New api/gemini.py and tests/test_gemini.py, api/server.py, web/workspace-analysis.js, web/workspace-investigation.js and .css. Optional local issue analysis uses GEMINI_API_KEY, explicit consent, verified public issue facts and an optional question. No private notebook access or live AI calls in tests. Three mocked tests passed. Fixed the route import collision caught in the first run. Validation passed, final suite 351 run with 7 missing Census key errors and 10 skipped. Roll back from runtime/option-b-before8, remove the two new files and restart. No new dependencies.

## 2026-12-16 Phase 9 local review
Allowed files web/workspace-investigation.js, web/workspace-research.js and this log. Extended KO/EN controls on main research pages. Content, some helper text and secondary screens remain in Korean. Chrome verified the Boeing company drawer, historical issue labels, language switching, July 2028 monthly and list calendar, and export dialog. Isolated two-section test with Python 3.12, Pillow 13.0.0 and ReportLab 4.4.10 generated PDF and confirmed both sections and six citations in Word and HTML. JSON round trip and public adapter passed in Node fixtures. Browser print/save dialog not exercised. No model or Census requests required. Source issues have no assessed risk levels, so no geographic risk inferred. No publication.
Python 3.12 with Node 24: validate passed. The standard suite ran 351 with 7 errors from missing Census key. A rerun using only a process-scoped offline-test-placeholder for CENSUS_API_KEY passed all 351. This is for mocked tests only. No environment files changed. Roll back changed scripts from runtime/option-b-before9 before other edits.
Local preview at http://127.0.0.1:8024/dashboard. Use python run.py serve --port 8024 with Python 3.11+ and export packages for subsequent sessions. Optional server-only GEMINI_API_KEY is loaded from the process environment or local .env by run.py. Never package it for GitHub Pages.

## 2026-12-16 — Dashboard, tariff references and report editing
Scope covers web/workspace.js, web/workspace-investigation.js and its CSS, web/workspace-research.js, api/research.py, tests/test_research.py and this log. Homepage company and industry browsing uses existing catalog links, with source counts rather than company size. Product HS references point to USITC and CBP for verification only. Added shared navigation, mobile calendar adjustments, report outline and unsaved export guard.
Chrome checks covered dashboard controls, DRAM links, narrow calendar weekdays and unsaved report export on an isolated store. Final narrow toolbar CSS was adjusted after inspection. JS syntax, public runtime and JSON checks passed. Two initial research errors exposed timestamp collisions. Added unique backup suffixes and a fixed-clock regression test. Validation passed and 352 tests passed with a process-only dummy Census key for mocked tests. No live API verification.
Rollback by restoring corresponding files from runtime/option-b-before10 to their original directories. Leave existing data and backups intact.

## 2026-12-16 — Supply navigation and research basket
Scoped to web/workspace.js, web/workspace-supply-chain.js, web/workspace-research.js and this log. Show the modern header during loading and on errors, including before graph requests finish. Label the basket consistently, tolerate unavailable report lists and invalid source arrays. Existing local catalog and research API only. No saved data edits.
Chrome on 8024 confirmed sidebar hidden during delayed graph loading, cart navigation during loading, Back to graph with one header, direct reload, simulated empty cart and report list 503. Original cart click failure did not reproduce in a clean session. Validation and 352 tests passed with a dummy process-only key for Census mocks. Restore the corresponding files from runtime/nav-fix-1 for rollback.

## 2026-12-16 — Facility map when EPA database is unavailable
Scoped to web/workspace-map.js, web/workspace.js and this log. On SQLite OperationalError from the EPA map endpoint, use /api/map with the existing core coordinates and source metadata. No database writes. Label partial scope, disable unsupported NAICS, filter the local list and markers together, and show coordinate precision. The separate EPA endpoint still returns HTTP 500 without runtime/epa_facility_candidates.sqlite.
Chrome on 8024 confirmed Intel and 인텔 matching both OR records, two markers, popup, state filtering, empty results and a mocked successful empty EPA response. Full EPA data unavailable for live testing. Validation and 352 tests passed with process-only Census mock key. Restore files from runtime/map-fix-1 to roll back.

## 2026-12-16 — Independent local data rebuild and workspace flows

- Scope includes ingest/state_registry.py, scripts/rebuild_public_data.py, tests/test_state_registry.py, api/{phase12_economy,workspace_data,research}.py, web/workspace{,-map,-economy,-research,-investigation}.js, web/workspace-investigation.css and this log. Python 3.11+ with SQLite FTS5 trigram support. No third-party Python packages added.
- Local recovery from an initialized prototype core uses python -m scripts.rebuild_public_data from the repository root. This skips existing database files. It requires network access for uncached public archives and NTFS hard link support in runtime. Keep runtime out of Git. Data is local to the Python preview, not part of the hosted static bundle.
- EPA FRS state single files from https://www.epa.gov/frs/epa-frs-facilities-state-single-file-csv-download for AK, CA, ID, MT, OR, WA, WY supplied 1,315,889 registrations and 1,087,564 coordinate pairs. Archive URLs and SHA-256 are in registry_import. The directory includes records without coordinates. Name matches do not identify ownership. No inferred supply relationships. Indexed search was checked against the previous query for Intel (142 matches at the tested bounds).
- Census TIGERweb generalized 2024 boundaries verified by ingest.geography_v6. 48 Northern California counties and 9 Bay Area counties are separate from statewide CA. Historical CBP county archives via ingest.phase12_cbp_bulk for 2017–2023 produced 728,668 records. Separate regional_cbp.sqlite, core preserved. No live API keys.
- Company issue summaries distinguish historical records from ongoing direct mentions. Dashboard map colors reflect explicit issue assessments. Added month links, facility and regional navigation, control translations, facility snapshots and coordinates in reports. English controls do not translate source content or every UI string.
- Chrome checks on localhost included calendar navigation, company drawer, research, supply chain, regional charts, mobile 390px layout, and Intel/인텔 with Oregon and NAICS 334413. Returned from Intel Aloha Campus to zoom 14 with filters preserved. Isolated cart to report flow tested, report metadata and coordinate chart tested in unittest. Validation and 353 tests passed using a process-only placeholder key for mock Census tests. Public adapter and JSON round-trip checks passed.
- Rollback by restoring changed pre-existing files from runtime/registry-build/{api,web,docs}. Set aside only the new importer, rebuild script, test and generated runtime/epa_facility_candidates.sqlite, runtime/regional_cbp.sqlite and runtime/v6_geography with server stopped. Preserve research.sqlite and kotra.sqlite. No deployment or commits.

## 2026-12-17 — GitHub Pages preview
Source branch feature/kotra-workspace-20261217 includes the reviewed workspace, local API, import scripts and tests. Publish only the static public allowlist built with scripts.build_public_site under /KOTRA-Supply-Chain-Intelligence/workspace-preview/ on gh-pages. Preserve existing root content, which contains additional public records and UI assets. Use hash navigation for calendar selection. Check the build in a browser and compare deployed publication.json with the source commit. No private databases, local notebooks, keys or raw archives. Roll back by reverting only the preview commit on gh-pages. Main is unchanged.

## Source-linked risk briefs
Scoped to web/workspace-investigation.js and its CSS. Issue, company and product views display a cited event, documented historical impact and suggested check from existing issue records. Company and product impacts require a matching target ID. English and Korean labels are available. JS syntax, data validation and 353 tests passed with a mock Census credential. Rollback by reverting this entry and the ivRiskBrief helper, its three calls and its CSS.

## English mode on dynamic workspace views
Updated web/workspace-investigation.js. The language switch handles asynchronously rendered text, field hints and accessible labels. Reviewed issue titles work offline. Additional prose uses the on-device browser Translator when available. Editable input values remain intact. Source records are unchanged. Validation and 353 tests passed with mocked Census credentials. Restore the previous language helper and toggle handlers to roll back independently of the risk brief.
Expanded offline English copy in workspace-investigation.js for all five investigation records, their evidence and follow-ups, catalog company names and industry names. Data validation and 353 tests passed. Rollback by reverting the added dictionary entries and compound-label handling.
Report language pass covers workspace-investigation.js, workspace-investigation-reports.js, workspace-research.js and public-runtime.js. Display copies translate known source text and report sections, charts, tables and citations. English HTML downloads use the preview renderer. Source snapshots stay in their original language. Revert these report-language changes for rollback.

## Offline English coverage
Scope covers web/workspace.html, web/workspace-english.js, web/workspace-investigation.js and this log. Generated translation candidates locally with Argos ko_en 1.1, SentencePiece and CTranslate2 using public catalog and workspace text. Corrected navigation, short labels, dates, counts and common research text. Generation tools are isolated in runtime. Browser checks with Translator disabled found zero Korean lines in rendered body text on ten workspace views and sampled company, issue and report detail views. Verified switching back to Korean. Input values, private notes, embedded frames and every possible data combination are outside this scan. Validation and 353 tests passed with a mock Census credential. Rollback by removing the new language script and its inclusion and reverting the offline dictionary additions.

## Screenshot feedback — report workspace and facilities
Updated the workspace investigation, report, analysis, research, supply chain and public runtime scripts plus investigation CSS. Report workspace explains saving items and drafting reports. Backup controls follow the title. KR and EN use pressed states. Public company cards filter by name/domain, country, industry and state using published facility links. Verified header order, calendar English, Intel/OR filtering and Korean restoration in the static build. Validation and 353 tests passed with a placeholder for Census mocks. Roll back via the previous feature-branch version of these files with earlier translation work preserved separately.

## Demo workflow and Pages refresh
Reviewed workspace UI, static adapter, translation catalog, research report generator and styles. Company briefings save a company and a relevant issue with any documented relationship path. Product briefings collect related issues. Historical impact and follow-up text use sourced snapshot records. Verified Washington to Boeing to HTML and Word at 1366px in Korean and 390px in English. Tested English HTML contained no Korean text. Validation and 353 tests passed with mock Census credentials. Rollback by reverting the source and preview commits on their respective branches.

## 2026-12-17 · AI, public data refresh and team staging

Scope covers api/gemini.py, research.py, operations.py, product_intelligence.py, server.py, run.py, the workspace investigation JS/CSS and research JS, product collector, refresh and team scripts, Caddy template, Gemini tests and deployment notes. No schema migration.

- Opt-in Korean and English analysis uses verified public issue facts. Company and product panels require direct links. Report summaries cover linked public issues. User notes and draft text stay local. Saved AI interpretations retain source links.
- Census US exports for five existing related HS headings passed October 2026 partner and world checks. September files remain in place. Federal Register returned 30 leads. Calendar title matches are unverified and separate from alerts. Historical timelines link to the associated entities.
- Local validation and 356 tests passed using a dummy Census key for mocks. Live two-issue English Gemini request returned three cited sections. Chrome with an isolated notebook and mocked generation passed policy, product, company save and report insertion checks. HTML and Word export and team HTTP boundaries passed tests. No live TLS proxy or external deployment test. See TEAM_PREVIEW.md.
- Rollback by stopping the new services, disabling automatic refresh and reverting these source changes to 5e6ff4b. Preserve runtime files, including new snapshots and reports. Export AI items before reverting because earlier clients may not recognize them.

## Public hosting refresh
Scope covers the public builder, runtime and calendar plus the isolated workspace-preview output on gh-pages. Added the reviewed Federal Register 2026-25447 listing as an unverified lead. Verified October Census snapshots, excluded both local keys, passed validation and 356 tests. Restore the previous preview folder from 5f800dd for rollback. Visitor data remains browser-local.

## Render public service preparation
Scope covers render.yaml, requirements-render.txt, scripts/render_app.py, render_build.py, build_public_site.py, the public adapter, investigation and research JS and test_render_host.py. Gunicorn serves only the isolated public build and a team-code-protected Gemini route. Reports remain browser-local. The build verifies the SHA-256 of the reviewed public dataset at gh-pages commit 5218cca. No private database or credentials are in the build.

On Render use New > Blueprint with branch feature/kotra-workspace-20261217 and the root render.yaml. Supply a rotated GEMINI_API_KEY in Render. Use the generated KOTRA_AI_ACCESS as the team code, never the Google key. Database validation and 358 tests passed. Local Chrome simulation checked calendar, product, saved analysis and summary insertion. Corrected SVG path selection. Live deployment is pending. Rollback by suspending the service and restoring the feature branch files from baab128.

## Public Gemini access
Changed render.yaml, scripts/render_app.py, web/workspace-investigation.js and tests/test_render_host.py. Hosted AI uses public dossier facts and an optional question with consent. The server key stays private. Shared limits of 6 requests per minute and 100 per rolling day reset with the single worker. Validation and 358 tests passed. Chrome with mocked generation verified code-free company analysis, saving and report insertion. Roll back to 579c805 with KOTRA_AI_ACCESS set to restore gated access.

## 한국어 README 갱신
README.md와 이 이력만 변경했습니다. 공개 배포본 b3484c7의 데이터와 소스 코드를 기준으로 Boeing 시연, Gemini 전송 범위, 보고서 보관, 로컬 실행과 배포 차이를 정리했습니다. 상대 링크와 공개 배포 버전을 확인했고 DB 검증과 단위 테스트 358개가 통과했습니다. 필요한 경우 이 문서 변경 커밋을 되돌리면 됩니다.
