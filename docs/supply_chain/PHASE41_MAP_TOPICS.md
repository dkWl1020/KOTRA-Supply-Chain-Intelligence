# Phase41 지도·관심 산업 범위

허용 파일: workspace-investigation.js/model.js, 관련 회귀 테스트, 본 문서와 TASKS/PROGRESS. 수용 기준: 알래스카 날짜변경선 경계가 지역 범위로 표시, 홈은 13개 산업 우선 선택, 기존 세부품목 URL 보존·상위 산업 전환, 지역 자료 부재와 전국 정책 구분, PC/모바일 검수. 운영 DB·수집 자료·AI 한도·Secrets 변경 없음. 기존 공개 스냅샷과 공식 경계 재사용; 새 데이터 수집 아님. 변경 전 백업 runtime/phase41_20261209/before, rollback은 해당 파일의 이번 diff만 복원 후 정상 재배포.

원인: Alaska GeoJSON의 양의 경도와 음의 경도를 그대로 Leaflet bounds로 계산해 전 세계 폭으로 표시. AK 표시 좌표만 양의 경도에서360도 차감하고 원본 경계는 보존. 공개 이슈13개로 지역·품목별 수집 공백도 실제 존재하며 세부 품목 교집합 필터가 빈 결과를 더 늘렸다. 홈은 산업 범위, 탐색 화면은 기존 세부 품목 유지. 원문 없는 지역 사건을 생성하거나 전국 정책을 지역 피해로 표시하지 않는다.

Phase40 네 기업 실제 AI 검수는 기존 네트워크 한도 도달로 승인 대기 상태. 본 지도 작업과 분리하며 완료로 기록하지 않는다.

검증: 격리 validate exit0, unittest exit0 /387 tests OK46.763초. PC1440·모바일390 실제 AK 지도 및 WY/PRD-HYPER→IND-PHOTO→IND-SEMI, 전체 지역 선택(region= 보존) 확인. 가로 넘침/console error0. 원문13이슈·기존 스냅샷 유지, 신규 자료 수집 아님. 실제 휴대폰이 아닌 viewport 검수.

공개 완료: source dab2397 / Pages89cb6ca built·HTTPS200, 공개44파일 Git bytes 일치. 공개 AK 지도 screenshot 및 모바일 수산 선택→FDA 예정 규칙/Trident2021 과거 사례 표시·overflow0 확인. 자료 SHA af902ccc... 유지. 배포 도구 첫 실행은 PYTHONPATH 누락으로 실패했으나 경로 설정 후 성공; 테스트 실패 아님. 로그 live_assets/live_status·패치 phase_41.patch 보존. 실제 AI4기업 검수는 별도 한도 승인 대기.
