# 중앙 허브 IPC 제어 구현

기준: f162adabdfde3a61e0d13e8ca3d8164984d7c9df. 이 커밋의 시험 실행 #47845056563은 두 시험 모듈의 격리 실행에 성공했다.

## 변경

이전 ProbeActivity는 store Activity를 시작하고 store가 ebook Activity를 시작했다. 새 구조에서는 허브 Activity가 화면을 유지하고, HubController가 명시적인 bindService 요청으로 :store/:ebook 서비스에 연결한다. 각 서비스가 자기 프로세스에서 로더를 만들고 Messenger IPC로 결과를 반환한다.

- HubController: STOPPED → BINDING → INITIALIZING → READY 상태 전이. READY는 어댑터 실행 결과와 PID 검증 후에만 설정한다.
- 요청마다 토큰과 owner를 검사하고 이전 요청 응답을 무시한다. 동일 모듈의 중복 시작은 무시한다.
- 중지 요청은 STOPPED 응답을 기다린 후 연결을 해제한다. 초기화/중지 응답 시간 제한이 있다.
- onServiceDisconnected/onBindingDied/onNullBinding/RemoteException을 실패로 보고하고 연결 자원을 정리한다. 재시작은 명시적 요청이다.
- ModuleService: 원본 이름의 시험 클래스 실행, 다른 owner 클래스 접근 거부, 바이트 해시 보존 확인을 자기 프로세스에서 수행한다.
- Application Context로 바인딩하고 Activity 종료 시 연결을 해제한다. 정상 종료는 프로세스 강제 종료가 아니라 서비스/로더 참조 해제이다. 메모리 회수 시점은 Android가 정한다.

## 실제 Android 회귀 시험

허브 화면에서 이벤트 기반으로 순차 검사한다. 다른 프로세스의 메모리나 객체 참조를 직접 전달하지 않는다.

1. store 중복 시작 요청: 초기화 1회와 READY 확인.
2. ebook 준비 완료: hub/store/ebook PID 상이, 같은 클래스 이름의 각자 구현 실행.
3. 이전 토큰 응답 무시.
4. ebook 중지 응답, store READY 유지.
5. ebook 재시작 성공.
6. 시험용 ebook 프로세스 강제 종료 후 허브의 연결 단절 감지, store 상태 유지.
7. ebook 재시작 복구.
8. 잘못된 APK 해시를 넣었을 때 READY 대신 FAILED.
9. 응답하지 않는 시험 어댑터의 초기화 시간 초과.
10. 정상 복구 및 두 모듈의 종료 응답.

HUB_SUITE_PASS가 모든 조건 후에만 출력된다. 빌드 스크립트는 각 검사 로그를 요구하고 크래시 버퍼도 확인한다. KILL_FIXTURE와 fault mode는 이 시험용 패키지 안에만 있으며 실제 원본 앱용 API로 제공하면 안 된다.

## 범위

현재 어댑터는 fixture.Shared/Dependency를 실행한다. 교보문고/교보eBook 원본 화면의 Resources/Context, Application/Provider 초기화, DB, JNI 연결은 구현하지 않았다. READY가 의미하는 것은 시험 어댑터의 준비 완료이며 원본 교보 화면 준비 완료가 아니다.

같은 APK의 프로세스는 UID/파일 공간을 공유한다. 별도 프로세스는 메모리 상태를 나누지만 저장소·보안 격리를 자동 제공하지 않는다. 허브는 수동 메모리 주소 할당자가 아니다.

코드와 CI를 함께 변경하며 결과는 해당 커밋의 GitHub Actions 로그로 판단한다. upload-artifact 저장 실패는 시험 통과와 별도 상태다.
