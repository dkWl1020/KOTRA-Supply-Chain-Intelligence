# Phase38 AI 답변·보고서 핵심 우선

허용 파일: api/risk_ai.py, deploy/public-ai/core.mjs, web/workspace-risk.js, workspace-case.js, workspace-investigation-reports.js, workspace-research.js, public-runtime.js 및 공통 스타일/관련 테스트, 본 문서와 TASKS/PROGRESS. 기존 구조화 응답 스키마·인용 검증·공식 사실·과거/현재 구분과 저장 기록은 보존한다.

수용 기준: AI 답변과 신규 보고서의 첫 화면에 핵심 리스크·관련 기업·우선 대응 표시. 긴 근거·전체 해석은 펼쳐보기 제공, 인용은 바로 접근. 공개 서버 프롬프트도 짧은 명사형·적용 조건 중심으로 정리. 기존 Secrets·동일 Durable Object·전역10/네트워크5 한도 유지. 공개 사이트 실제 질문1건을 수동 전송하여 답변/주장별 인용/공식 링크를 검수하고 PC·모바일 및 보고서 출력 확인. 오류는 실제 결과대로 기록하며 자동 재시도/한도 확대 없음.

운영 DB 쓰기·새 외부 자료 수집 없음. runtime/phase38_20261208/before에 변경 전 파일 보존. 격리 백업 DB/source mirror에서 validate 및 전체 unittest, syntax/diff 검사 후 검토 파일만 push/공개 반영. 롤백은 이번 변경 바이트 또는 이전 Pages/Worker 아티팩트의 정상 후속 배포로 한정. 개인 저장 기록은 초기화하지 않는다. phase_38.patch·검수 로그·체크포인트 보존.

## 구현·로컬 검수

허용 범위에 api/risk_briefings.py 및 tests/test_investigation_flow.py 추가. AI 생성 프롬프트 v4: 한국어 명사형, 항목당100자 이내 권고, 최대3사실/3대응/2후속 질문, 기존 적용 조건·과거 구분·정확한 claim/action별 인용 검증 유지. 형식/응답 스키마와 기존1600자 호환 검증 한도는 유지하며 긴 기존 답변은 UI에서 펼쳐보기로 보존한다. 새 제목이나 확정 위험등급을 만들지 않는다.

AI 결과 핵심 리스크→관련 기업→우선 대응, 각 주장 바로 아래 공식 인용 링크. 전체 사실·실행 절차/조건·모델 정보·후속 질문은 접힌 영역. 실제 답변→요약 보고서 버튼으로 개인 보고서 생성, 원래 해석·claim/action/source ID·URL은 AI 근거 부록에 고정한다. 신규 일반 보고서·바구니 보고서도3요약 선두, 원래 근거/조건표/시계열은 보존하며 HTML에서는 펼쳐보기. 기존 보고서/개인 메모를 자동 수정하지 않는다. 검증된 v2 브리핑을 호환 허용해 기존8개를 재생성/삭제하지 않는다.

루프백8039 정적 미리보기에서 기존 실제 CHIPS 브리핑 표시, 단독 보고서 생성, AI 브리핑→요약 보고서 생성·PC1440/모바일390의3영역·원문·적용 조건 확인. 긴 기존 답변이 보고서 요약에 그대로 나오던 중간 상태를 발견해 표시 요약과 전체 AI 부록을 분리했다. 모바일 보고서 preview screenshot 확인. 실제 HTML/DOCX 다운로드 경로와 파일 확인, DOCX ZIP/XML의3요약 제목·공식 URL·전체 조건 보존 확인. HTML은3 report-key·닫힌 상세 근거/표·출처. PDF는 기존 인쇄/저장 기능을 유지하며 이번 OS PDF 저장은 아직 검증하지 않았다. 로컬 AI 생성 호출 없음(공개 Worker는 허용된 공개 origin에서만 이용).

격리 mirror/기존 온라인 백업 DB에서 validate0,386unittest OK47.422초 및 JS syntax/whitespace 통과. 최초386검증은 legacy fixture의 paths 누락으로1실패43.814초, (a.paths||[]) 처리 후8표적 및 전체 재검증 성공. 운영DB/원본 공개 데이터·13분석·8AI브리핑·개인 운영 기록 변경 없음. 모든 stdout/stderr·검증 manifest는 runtime/phase38_20261208에 저장. 실제 새 공개 질문·Worker/Pages 배포 검수는 다음 절에 기록한다.
