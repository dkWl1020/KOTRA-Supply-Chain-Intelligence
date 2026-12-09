# Phase36 기업별 공식 리스크·대응 보충

## 범위와 완료 기준

베스타스·론자·트라이던트·AMD·머스크의 공식 자료를 읽고 기업 상세→이슈→조건부 대응→원문을 연결한다. 허용 파일은 `data/issue_dossiers.json`, 관련 `tests/test_investigation.py`, 신규 검증 테스트, 본 문서와 기존 TASKS/PROGRESS의 이번 작업 기록이다. 공개 빌드는 기존 검토된 Phase35 스냅샷의 카탈로그·지도·교역을 보존하고 이슈/분석만 보충한다. 공개 AI Worker에는 같은 공개 근거를 반영한다. 운영 SQLite와 개인 조사 기록은 변경하지 않는다.

자료는 발행 기업/기관의 공식 원문만 사용한다. 원문 URL·공개일(확인되지 않으면 null)·관찰일·내용 해시는 구분하며 원문 수집 기록과 전 파일 백업은 무시되는 `runtime/phase36_20261208/`에 둔다. 기업 간 관계를 새 피해 전파나 규제 적용 확정으로 취급하지 않는다. 트라이던트 2021년 특정 로트 리콜은 과거 사건이다. 론자의 위험관리 체계는 현재 사고 발생의 근거가 아니다. 머스크 운항 예정일은 법정 기한이나 실제 항해 완료일이 아니다.

수용 기준: 다섯 기업 각각 직접 연결된 이슈·복수 공식 URL·적용 조건이 있는 대응 제공, 과거/현재 구분, 허위 경보 없음, PC/모바일 실제 화면에서 상세→이슈→대응 및 공식 링크 확인. 격리 소스/기존 온라인 백업 DB에서 `python run.py validate`와 `python -m unittest discover -s tests -v`의 exit code와 stdout/stderr 저장. 새 스냅샷과 Worker의 근거 일치 확인, 비밀키·적재시점·개인 기록 제외, 검토 파일만 commit/push.

롤백: runtime에 보존한 이번 작업 이전 바이트로 이번 변경 부분만 복원한다. 공개 배포는 이전 Pages 트리와 Worker 근거 아티팩트를 새 정상 커밋/배포로 복원한다. force/reset/운영 DB 교체는 하지 않는다. 기존 미커밋 문서는 보존하고 이번 추가 기록만 stage한다.

## 상태

공식 자료 확인 및 보충 구현 진행 중. 실제 테스트·화면·공개 반영 결과는 수행 후 아래에 기록한다.

## 구현 및 검수 기록

허용 파일에 `web/workspace-investigation-model.js`를 추가했다. 품질·프로젝트/공급 연속성/운항·물류 유형을 분리하여 론자를 재난 발생, 머스크를 규제 변경으로 오인하지 않게 했다. 기존 8개 이슈·분석·실제 Gemini 브리핑은 보존하고 새 5개 직접 연결 이슈·15개 조건부 대응·10개 공식 출처를 추가했다. 현재 검토 4건/과거 사례 1건이며 새 실제 피해·위험등급·공급망 edge를 만들지 않았다. 운항 예정2건만 달력에 등록하고 리콜 제품 표시기한은 등록하지 않았다.

공식 원문은 Vestas의 Nasdaq 발행사 공시/공급사 포털, Lonza 연차보고서 Group Operations/Compliance and Integrity, FDA 게시 Trident 회사 회수문/FDA 회수 지침, AMD 2026-11-04 10-Q/BIS EAR748, Maersk 2026-11-16 공지/2026-12-02 시장 업데이트를 사용했다. 상세 URL·발표일·문단은 data의 source별 기록을 따른다. 직접 HTTP 원문8건200·바이트 SHA256 저장. Lonza2건은 HTTP403으로 중단했으며 web 도구에서 읽힌 공식 본문을 검토한 기록으로 구분했다(로컬 원문 파일·해시는 미확보, 성공으로 꾸미지 않음). 출처 관찰일은 공개 빌드 clean에서 제거한다.

로컬 정적 미리보기8036에서 PC1440×900/모바일390×844, 5기업×2 총10회 실제 UI 검수: 네트워크 중심 기업→Enter 선택→기업 상세→해당 직접 이슈 적용·대응→대응 탭→적용 조건 펼치기 성공. 각3개 공식 절차 링크, 페이지 가로 넘침0, Trident 과거 사례 표시 및 나머지 현재 검토 구분. Maersk 모바일 대응/Trident 모바일 상세 스크린샷 직접 확인, console error0. 실제 휴대폰 하드웨어가 아닌 브라우저 viewport 검수이다. 검수 locators는 native dialog에 role 속성을 가정한 no-match/중복 링크 strict error/이전 대화상자 잔류를 수정해 성공한 전체 흐름으로 재실행했으며 제품 오류로 기록하지 않는다. 개인 대응 입력은 작성하지 않았다.

신규2개 테스트는5기업 직접 연결·공식 출처·대응 링크·적용조건·미평가/비경보 및 리콜 로트/계획 날짜/미확인 발행일 보존을 검사한다. 기존 historical 개수 고정2 단언을 기존2+추가사례 포함 조건으로 수정했다. 7개 표적 테스트 exit0. 전체 격리 검증·공개 배포 결과는 후속 기록한다.

전체 격리 검증: validate exit0, unittest exit0 /383 tests OK61.099초. 실제 Python3.11 설치 실행 파일 사용. stdout+stderr는 runtime/phase36_20261208/final_validate.log 및 final_unittest.log에 저장. 기존 Phase32 온라인 SQLite 백업을 둔 격리 mirror에 staged 소스를 반영했으며 운영 DB 쓰기는 없다. JS syntax/diff whitespace 검사 통과. 공개 반영은 다음 절에 기록한다.

### 사용자 후속 요청: 기업 소개 문장 정리

허용 범위에 api/supply_chain_data.py, data/supply_chain_reference.json, workspace-case.js 및 workspace-investigation.js 추가. Trident 공식 홈페이지(https://tridentseafoods.com/ 의 Anchored In Alaska/Capabilities/Premium Food Service)를 추가로 읽고 실제 사업 소개로 교체했다. 자동 프로필은 기록의 존재를 설명하는 문장 대신 주요 공급·조달 품목을 표시하고, 실제 검토한 사업 소개는 보존한다. 기업 상세 상단의 반복 주의 문장과 하단의 중복 이슈 블록을 제거했다. 과거 상태 배지·직접/공급망 단계 구분·대응 적용 조건·원문·자료 범위는 보존한다. 현재 사고나 규제 적용을 새로 단정하지 않는다. 후속 수정 후 전체 검증과 PC/모바일 검수를 재수행한다.

## 최종 공개 반영 및 후속 검수

후속 문구 수정까지 검증한 실행 소스 `77c543507218819c33aa7a5ce89ef1f6678eae0b`와 Pages `f778c5f83557ddbe85253a01a0fdcab3dc4a5dee`를 push했다. 공개 build built/HTTP200, public-data SHA256 `efb2057999b5c27af84596f168d8689f95066cb74b4be91fb4cb9d5ec61c4374`; 공개44파일 전부 배포 Git 바이트와 일치했다. source branch는 codex/supply-chain-workspace, 배포는 gh-pages이다. 최종 문구 수정 후 격리 validate exit0, unittest exit0/383 tests OK46.089초. 기존 미커밋 파일은 보존했다.

공개 HTTPS 주소에서5기업×PC1440/모바일390 총10흐름을 다시 실행했다. 각 네트워크→기업 상세→대응3개→조건 펼치기 성공, 가로 넘침0/console error0. Trident는 사업 소개 교체·상단 반복 주의 문장 제거·중복 이슈 블록 제거·과거 사례 배지 보존을 공개 모바일 스크린샷으로 확인했다. 실제 별도 휴대폰 하드웨어에서 수행했다고 주장하지 않는다.

Worker 버전 `3a87e8dc-0957-465f-9ab1-c0592ca20d98`, 공개 capabilities의 configured=true/소스 일치/근거 버전 `cda43644a6004c1a5f98844f41d93cd718a21253bbe42165459603c8031b09ca` 일치 확인. 새5이슈의 서버 selectAnalysis·입력해시 선택 통과. 기존 Secrets/동일 Durable Object 및 global10/network5 한도 유지, 카운터 초기화·새 키·추가 Gemini 생성 호출 없음. 기존8개 실제 생성 AI 브리핑은 그대로 유지되며 새5건의 미리 생성된 AI 브리핑을 만들었다고 주장하지 않는다. 새5건도 공개 질문용 근거에 포함되어 있다.

로컬 원문403인 Lonza2건은 공식 웹 도구 본문 검토와 직접 다운로드 실패를 구분했다. npx --no-install 버전 확인은 루트에 해당 패키지가 없어 exit1(자동 설치 없음), 기존 runtime/phase30 tools의 Wrangler4.171.1로 정상 배포했다. 검증·스냅샷·배포 로그는 ignored runtime/phase36_20261208에 있다.

체크포인트: 요청한 공식5사 보충·조건부 대응·과거/현재 분리·기업 소개 문구 정리·PC/모바일 및 공개 검수·배포 완료. 로컬 운영 DB/개인 기록은 배포하지 않았다. 이슈13/기업75/관계61/기존 AI브리핑8. 후속 수집 때는 각 회사의 더 최신 공식 공시·운항 공지를 대조하고, 입력해시가 바뀌면 Worker evidence를 같이 갱신한다. 신규 사고로 승격하려면 개별 영향 근거가 필요하다. 이 기록만을 근거로 새 수집·호출을 자동 실행하지 않는다.
