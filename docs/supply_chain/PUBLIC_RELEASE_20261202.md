# Phase26 기업 정보 보충 및 공개 열람 사이트

## 요청과 범위

사용자가 마이크론 외 기업들의 제품·공급사·고객사·시설 보충, 공식 관계 추가, 네트워크에서 상세로 이어지는 검수와 push를 승인했다. 공개 범위 질문에는 **링크를 아는 누구나 열람**을 선택했다. 적재시점 비노출을 유지한다.

허용 파일: `data/supply_chain_reference.json`, 해당 schema, `api/supply_chain_data.py`, `api/research.py`, 기업 상세 UI, 공개 전용 model/runtime와 build script, 관련 테스트·이 문서·진행 문서·phase26 patch. 기존 dirty 파일과 원문·운영 DB·조사 기록은 보존한다. 새 Python/JS 의존성 없음.

## 데이터와 표시

- 참조 기업·기관75, 관계61(기존47+신규14), 근거 출처189. 회사·기관·지역 시설을 법인 수로 합산하지 않는다.
- 별도 검토한 회사 사업 프로필49(기존 Micron 포함), 나머지26은 실제 근거 관계에서 제품과 상대방을 추출한 프로필이다. 후자를 독립 회사 개황 조사로 주장하지 않는다. 공식 기업 사이트 또는 기업 소개 링크75개를 제공한다.
- 회사 디렉터리 시설41개를 보충했다. 기존 시설과 ID가 같은 E.C. Phillips 기록1개는 주소·근거만 추가한다. 최종 시설75개이며 회사/기관47곳에 관련 시설이 있다. 기업별 실제 거래처 전체나 모든 사업장을 확보했다는 의미는 아니다.
- SK hynix·Samsung·Foxconn·SPIL·Oracle, KAI·Korean Air·Trident·NWSA·Port of Oakland·Alaska Railroad, Roche Basel·Lonza Geleen·Boeing Everett/Renton 등의 자료 추가. 본사·지원센터·행정 접수 사무소·공장 유형을 구분한다.
- 회사 디렉터리 연결은 `related_company_id`와 근거로 저장하며 `owner_company_id`/`operator_company_id`를 만들어내지 않는다. 신규 좌표는 모두 null. Meta 개인정보 우편주소와 Anthropic PMB는 물리 시설로 승격하지 않았다. Oceanside는 CA 전체이며 North CA에 넣지 않는다.
- AMD→Microsoft/Meta/Oracle, Micron→Samsung, Samsung Electro-Mechanics→Samsung Electronics, AWS→Anthropic Rainier, GE Aerospace→Boeing/Korean Air, Maersk→Vestas, Calpine→SMUD, Vestas→Vattenfall, Boeing→Maersk Air Cargo 등의 제품·계약별 관계를 보충했다. 협약/계획/과거 도입과 실제 인도 상태를 구분한다. Maersk Air Cargo와 모회사는 별도 ID다.
- 신규 원문은 공식 기업·제품·기관 HTML/PDF 내용 검토 또는 명시된 공식 검색 발췌 검토다. 로컬 원문 파일이 없는 경우 hash/snapshot이 있다고 주장하지 않는다. Meta 회사 소개는 공식 검색 발췌 검토이고 지역·로그인에 따라 열람 조건이 다를 수 있다. SEC 추가 수집은 하지 않았다.

## 공개 버전

기존 Python 서버는 `127.0.0.1:8020`에 유지한다. GitHub Pages에는 운영 DB 대신 검토한 공개 기업·관계·제품·사업장·공식 사건과 경계·EPA 위치 읽기 모델을 JSON으로 내보낸다. `events.csv`/`regulations.csv`/참조 ID로 범위를 제한한다. 제품 관계는 필터를 거친 카탈로그에서 생성하며 DB를 다시 무제한 조회하지 않는다.

공개본은 hash 경로로 4메뉴·직접 기업 링크를 지원한다. 네트워크 방향·1~3단계·산업·기준일·계획 필터·상세·원문·SVG/PNG 흐름을 기존 UI와 공유한다. 거대한 로컬 FRS/SEC 검색·경제 DB·관리자 쓰기 기능을 공개 API인 것처럼 제공하지 않는다. 공개 탐색은 검토한 기업과 제품에 한정된다.

방문자 메모·보고서는 `kotra-public-research-v1` LocalStorage에만 저장한다. 다른 컴퓨터/사용자와 자동 동기화되지 않는다. HTML/DOCX 다운로드와 브라우저 PDF 인쇄·저장을 지원한다. 공개 보고서는 선택 자료의 본문·관계표·원문을 내보내며 로컬 서버의 PDF/DOCX 차트 렌더 엔진과 동일 기능이라고 주장하지 않는다. 적재/수집 metadata는 JSON에서도 제거하고 원문 발표·관측일은 유지한다.

Sites 프로젝트 등록은 1회 수행했으나 workspace의 인터넷 게시 비활성화로 공개 전환이 거절되었다. 미게시 프로젝트 식별자는 로컬 `.openai/hosting.json`에 보존했다. 정책을 바꾸거나 Python 서버를 터널로 노출하지 않았다. 사용자가 소유한 기존 public GitHub 저장소의 별도 `gh-pages` artifact branch를 사용한다. 소스 branch는 `codex/supply-chain-workspace`; main/develop은 변경하지 않는다.

## 재생성·배포

공개 데이터는 자동 실시간 수집이 아니다. 최신 공식 발표는 각 원문에서 확인할 수 있다. 새 공식 자료 검토 후 다음처럼 빌드한다.

```powershell
python -m scripts.build_public_site --output dist --base-path /KOTRA-Supply-Chain-Intelligence/ --api-origin http://127.0.0.1:8020
```

빌드는 기존 DB를 읽기 전용으로 열고, 로컬 HTTP에서는 EPA 지도·공식 발표의 허용 필드만 읽는다. 운영 데이터를 초기화하지 않는다. `dist`에는 public JSON, 기존 vanilla UI/Leaflet LICENSE, `.nojekyll`, 소스 SHA·데이터 SHA를 담은 `publication.json`이 생성된다. `runtime/`, `.env`, SQLite, 개인 리서치, ZIP·원문 raw·Figma 댓글을 복사하지 않는다. Pages는 `gh-pages` root를 배포 대상으로 사용한다. 전체 작업 트리를 Pages에 업로드하지 않는다.

## 검증과 수정 이력

- Python3.11 로컬 인터프리터 사용. core DB 온라인 백업 및 source mirror에서 exact `python run.py validate`, `python -m unittest discover -s tests -v` 실행. 비밀키 대신 offline Census placeholder를 해당 subprocess에만 제공한다.
- 1차 validate exit0, 340 tests OK(59.937s). 추가 회귀 검사 후 validate exit0, 342 tests OK(56.862s). 최종 소스 검증은 아래 배포 기록과 `runtime/company26_20261202/verification.json` 참조. stdout/stderr는 같은 폴더 log에 보존한다.
- 공개 JS 구문, 방향/병렬선/순환/날짜 검증, 미검증 시설 배제, 디렉터리 연결≠소유권, 입력품목≠제조품목, 공개 제품 분리, DOCX ZIP/CRC/XML/한글·escaping 검사.
- 실제 PC: 홈→NVIDIA 상세→기업 중심 관계망→HPE 노드→기업 상세. 제품/조달·고객·시설·원문 확인. Boeing 상세에 KAI/GE/대한항공/Maersk Air Cargo와 Everett/Renton 확인. 공개 탐색·브라우저 저장·보고서 생성·DOCX 내보내기 버튼·근거 분석 확인.
- 실제390×844: 메뉴 열기→홈→Lonza 상세→시설 탭. 글자/버튼/제품 카드와 사업장 원문 표시 확인. viewport 복원.
- 발견·수정: publicPath script 순서, null region의 export, 공개 footer 제거로 메뉴 초기화 중단, PDF 링크 label MutationObserver 반복 갱신. 마지막 문제는 1회만 갱신하도록 수정하고 반복 호출 회귀 검사를 추가했다. 오류가 난 이전 검수 탭과 로그를 성공으로 혼동하지 않는다.
- OS 다운로드 폴더에 실제 저장됐는지는 CUA 다운로드 수신 한계로 확인하지 않았다. 파일 생성은 DOCX ZIP/XML 검사, live UI는 버튼 실행까지 구분한다.

## 롤백·이어가기

작업 시작 전305파일의 bytes/hash가 `runtime/company26_20261202/before/`와 baseline.json에 있다. `patches/phase_26.patch`는 이 작업의 차이만 담는다. 이전 dirty 문서 전체를 과거 Git 버전으로 되돌리지 않는다. 운영 DB 파일 교체/보통 파일 복사는 수행하지 않았다. 새 참조 batch·이번 UI/API hunks와 새 공개 파일만 범위별 복구할 수 있다. 공개 배포는 이전 `gh-pages` artifact tree를 새 정상 commit으로 되돌려 복구하며 force push를 쓰지 않는다.

실제 공개 URL·최종 소스/배포 commit과 HTTPS 검수 결과는 배포 완료 후 이 문서 끝에 추가한다.

## 실제 배포 완료 기록

- 공개 URL: https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/
- 소스 구현 commit: `53b5f360f9a4b20472275dd02a1897ccb5c83e76` (`codex/supply-chain-workspace`), 원격 ref 대조 일치.
- Pages artifact: `82859eabcde02a92f56527476a5d5268def203d3` (`gh-pages` root). GitHub build `built`, 오류 null, public true. 처음 설정 POST는 이미 활성화됨409를 반환했고 GET으로 실제 `gh-pages` 설정·완료 빌드를 확인했다.
- 인증 없는 HTTPS200. `publication.json`과 공개 데이터 SHA256 `0cb4f5b951e499920758473068b87c7dfdae6b64a6c2840cda7e2439bb9c2455` 일치. 공개 파일32개 모두 원격 Git blob과 byte/hash 대조 통과.
- 실제 공개 주소에서 기업 상세75개를 모두 열고 제목·공식 링크·탭4개를 검수: 실패0. 공개 네트워크23노드→HPE→기업 상세→HPE 중심15노드 재탐색, 리서치 초기0개 확인. 해당 live tab console errors0. 로컬 기업 상세 API75개도 모두 정상. 직접 홈페이지까지 모든 외부 사이트의 로그인/지역/접근 제한이 없다는 주장은 하지 않는다.
- 최종 **실제 staged source** 격리 검증: validate exit0, 342 tests OK(42.763s), Python AST/JS구문 및 whitespace 통과. 중간 로컬 시험 성공과 실제 공개 화면 검증을 구분한다.
- 운영 DB/env/개인 조사 자료 미게시, main/develop 미변경. 공식회사·제품·관계·사업장 자료는 원문 범위만 제공한다. 28개 기관/기업은 정확한 시설을 추가하지 않았으며 시설 탭에서 해당 기업 공식 근거를 제공한다. 자료 부족을 가짜 시설로 채우지 않는다.
- Phase26 패치는 로컬 `patches/phase_26.patch`; 정/역 적용·내용 일치 로그는 `runtime/company26_20261202/patch_checks.json`. 기존 Phase25와 시작 전 dirty 파일 유지. 임시 검수 서버8030만 종료하며 사용자 로컬8020 서버는 유지한다.
