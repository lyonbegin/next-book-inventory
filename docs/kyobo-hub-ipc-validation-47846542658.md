# 중앙 허브 IPC 검증 결과 — 2026-12-07

검증 코드 커밋: [17b0d6c43920c6eec6f866e6926aeb246ff22abb](https://github.com/lyonbegin/next-book-inventory/commit/17b0d6c43920c6eec6f866e6926aeb246ff22abb).
실행: [#47846542658](https://github.com/lyonbegin/next-book-inventory/actions/runs/47846542658), job 146723708748.
환경: GitHub Actions Ubuntu 24.04, Java 17, Android API 34 Google APIs x86_64 에뮬레이터. 컴파일 SDK 35, min API 28.

## 실제 결과

| 항목 | 확인 결과 |
|---|---|
| Java/DEX/APK 컴파일, 정렬·서명 | 성공, FIXTURE_APK_COMPILE_PASS |
| APK 설치 | adb Success |
| 중앙 허브 PID | 3021 |
| store 서비스 PID | 3101 |
| ebook 서비스 최초 PID | 3167 |
| 오래된 토큰 응답 | STALE_REPLY_IGNORED ebook |
| IPC 중지 응답 | STOP_ACK_PASS |
| 모듈 재시작 | RESTART_PASS |
| ebook 프로세스 종료 감지 | PROCESS_DEATH_PASS, process disconnected |
| ebook 복구 PID | 3274, RECOVERY_PASS |
| 잘못된 APK 해시 | BAD_HASH_PASS, APK hash mismatch |
| 초기화 무응답 | TIMEOUT_PASS, initialization timeout |
| 두 모듈 최종 종료 응답 | store/ebook STOPPED |
| 전체 시험 | HUB_SUITE_PASS original_kyobo_ui=false, HUB_FIXTURE_IPC_RUNTIME_PASS |
| APK 다운로드 산출물 저장 | 실패: Artifact storage quota has been hit |

시험 실행 통과와 산출물 업로드 실패는 별도 결과다. 업로드 단계는 continue-on-error로 구성되어 전체 job 결과만 보면 업로드 실패를 놓칠 수 있다. 완료 후 artifacts 목록이 빈 것을 추가 확인했다. 이 실행으로 다운로드 가능한 APK 링크는 확보하지 못했다.

## 구현 차이

기존에는 store Activity가 ebook Activity를 직접 시작했다. 이제 허브 Activity가 화면을 유지하며 HubController가 각 소유자 프로세스의 비공개 Service에 bind하고, Messenger IPC로 준비/실패/종료를 확인한다. 원본 클래스명을 재작성하거나 다른 프로세스의 객체 포인터를 전달하지 않는다. 로더 생성은 해당 서비스 프로세스에서 수행한다.

상태는 STOPPED, BINDING, INITIALIZING, READY, STOPPING, FAILED로 구분한다. 요청 토큰과 소유자를 확인하며, 로더 초기화 결과와 분리된 PID를 받은 뒤 READY가 된다. 프로세스 사망은 실패로 전환하고 명시적인 재시작으로 복구한다. 일반 stop은 서비스/로더 참조 해제이며 프로세스 종료 또는 즉시 메모리 회수를 보장하지 않는다.

## 아직 미구현/미검증

이 시험은 fixture.Shared/Dependency라는 시험용 모듈 두 개를 실행했다. 교보문고와 교보eBook 원본 화면 실행, 원본 Resources/Theme Context, Application/Provider 초기화, DB 격리, JNI/ABI 연결은 검증하지 않았다. READY는 시험 어댑터의 준비 완료를 뜻한다. 이 코드를 완성된 교보 통합 앱으로 표시하면 안 된다.

참고 구현: [HUB_CONTROLLER.md](../kyobo-isolation-qa/HUB_CONTROLLER.md), [HubController.java](../kyobo-isolation-qa/src/kr/hitel/isolation/HubController.java), [ModuleService.java](../kyobo-isolation-qa/src/kr/hitel/isolation/ModuleService.java).
