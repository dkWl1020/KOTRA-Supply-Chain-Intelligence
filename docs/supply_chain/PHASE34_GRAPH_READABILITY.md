# Phase34 관계도 기본 가독성과 기업→리스크→대응

허용: workspace-supply-chain.js, workspace-risk-network.js, workspace-layout.js/css, workspace-case.js, 진행 문서. 화면의 기업명16px/중심18px, 최소 노드46px/중심58px 및 연결선2.8px 유지(전체 보기·resize 포함), 실제 점유 범위 fit. 이슈 관계도는 최소80% 축척의 가로 스크롤로 읽기 크기 확보. 보조 설명은 작고 옅게, 핵심 제목/관계명은 진하게. 기업 상세에서 기존 공식 연결 기업의 이슈·대응 바로가기 제공.

검수: exact 격리 validate/unittest·JS syntax, PC1440/모바일390 기본 명칭·선 굵기·겹침/넘침·선택과 기업 상세→해당 기업 리스크→대응→관계망, 공개 smoke/asset hash, patches/phase_34.patch 정역 검증. 자료: 기존 phase33 검토 공개 snapshot만 재사용, 새로운 위험·피해·관계 추론 없음. 복구: runtime/phase34_20261208/before·baseline 및 해당 patch, 기존 dirty/운영 DB/개인 기록 유지. AI 호출/키/한도/새 데이터 수집 없음.

## 구현·격리 화면 검수

캔버스 scale의 역수를 글씨/노드/아이콘/관계명에 보정하고 비축척 stroke로 선 굵기를 유지한다. 변경된 노드 반지름에 맞춰 연결 끝점도 다시 계산한다. 최소 여백이 큰 layout 전체 대신 실제 점유 좌표를 fit한다. 다중 관계(8개 이상)는 기본 배율 최소0.8의 중심 기업 주변에서 시작해 드래그 탐색, 전체 보기는 명시 선택으로 남겼다. 모든 기업을 모바일 한 화면에 보인다고 주장하지 않는다. 이슈 관계도는 원래 topology의80% 이상 폭을 유지하고 내부 가로 스크롤로 읽는다. 관계 데이터 자체는 변형하지 않는다.

모바일390 실제 마이크론4개: transform scale0.54545에서 root font33.0003px→화면18px/peer29.3336→16px, node폭57.93/45.95px, 연결선2.8px. 전체 보기 후에도 동일 가독성. 최종 스크린샷에서 기업명과 선 확인, 관계명은 선택한 선에만 나타나 노드명을 가리지 않는다. PC1440 scale1.15에서도18/16px 동일.

PC: 엔비디아 네트워크의 마이크론 선택→근거 패널 기업 상세→기업 리스크 박스 CHIPS→3 대응 정리(actions 표시·마이크론 맥락)→2 공급망 조사 복귀. 모바일: 마이크론→기업 상세 열기→CHIPS 이슈→대응, 이어 기업 상세 전력 이슈의 대응 보기→해당 이슈/actions 확인. 신규 이슈 박스는 `company_ids`가 직접 일치하는 기존 자료만 사용하며 관련 이슈가 없는 회사에 위험을 만들어 표시하지 않는다.

모바일 이슈 관계도 width768/viewBox960으로 root22px→17.6px, 가로 넘침은 내부에서 처리/문서375px 유지. 홈 보조 설명11.2px/rgb133,146,163, 제목19.2px로 위계 분리. browser console errors0. 실제 검수는 port8034의 별도 저장소, 공개 사용자의 개인 기록을 바꾸지 않았다.

필수 validate exit0/unittest exit0·JS syntax·stage/mirror hash 일치. runtime final_validate.log/final_unittest.log에 stdout/stderr/exit와 실제 테스트 수·시간 저장. phase32 온라인 backup 기반 격리 mirror 재사용, 운영 DB 미접근. 공개 배포 결과는 아래 후속 기록으로 구분한다.

## 공개 반영·최종 검수 완료

실행 source fb7103ca2eb54b5e7dadd79c0301bcfde812c389 / Pages ca88e54b8f7c5f85874769eaf9e2b0a2257d7d03. Pages built/HTTPS200/44개 공개 파일 Git bytes 일치. public-data hash232c5b904f72c4f75f6e63d71e89d1af5bb25d3ce6a2e1a846fa8ed5695e4585 유지. 공개 URL https://dkwl1020.github.io/KOTRA-Supply-Chain-Intelligence/

실제 공개 PC1440 reload: 보조 설명11.2px/rgb133,146,163. 마이크론 관계도 scale1.15/글씨15.6522px→화면18px/비축척 선2.8px→기업 상세→CHIPS 리스크→대응(actions 표시, 마이크론 유지)→관계망 복귀. 모바일390에서 scale0.54545/33.0003px→화면18px·root노드57.93px·선2.8px/문서375px, 스크린샷에서 기업명·연결선 명확히 확인. 마이크론→기업 상세 열기→전력 이슈 대응 보기→해당 이슈/actions 표시. 공개 console error0, 가로 넘침 없음. 개인 메모/질문/보고서/바구니 추가 없음.

최종 exact source validate0/unittest0,378 tests OK239.432초. JS syntax/manifest 일치. 새 AI 호출·요금·Worker/한도 변경 없음. source 및 gh-pages normal push, 이후 문서 기록 commit은 실행 코드를 바꾸지 않는다. patches/phase_34.patch 정·역 check/apply exit0, 기존 dirty/개인 기록 보존. 요청 범위의 잔여 필수 작업 없음.
