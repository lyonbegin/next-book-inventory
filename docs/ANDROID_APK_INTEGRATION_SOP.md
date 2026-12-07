# Android APK 통합 표준 작업 매뉴얼 (SOP) v1.0
2026-12-07 | 적용 범위: 권한이 확보된 Android 앱의 비공개 통합·호환성 QA

## 0. 공통 원칙
- 앱 이름·개수·기술 스택과 무관하게 아래 G00~G15 순서를 적용한다. 기존 앱의 기능과 리소스를 보존하는 것이 목표이며, 임의 대체 UI는 사용하지 않는다.
- 모든 설치·컴파일·검증은 GitHub Actions에서 순차 수행한다. 동일 프로젝트에서 빌드/실행을 병렬로 하지 않는다. 준비한 SDK/AVD/도구 및 정확한 입력 해시의 APK 캐시를 재사용한다.
- 모든 게이트에 PASS/FAIL/BLOCKED/N/A를 기록한다. N/A는 적용 불가능한 객관적 근거가 있는 경우만 허용한다. 필수 게이트의 FAIL/BLOCKED가 남으면 완료 판정 금지.
- 분석 도구 실행 성공, 문제 검출 성공, 문제 수정 성공, APK 서명 성공, 설치 성공, 화면/기능 검증 성공은 별개 상태이다.
- 입력 소유권·수정 권한·배포 권한을 확인한다. 비공개 QA와 배포는 구분한다. 인증·DRM·라이선스·서명 검증·서비스 제한을 우회하지 않는다. 승인되지 않은 APK 공개 및 원본 데이터 전송 금지.
- 원본·기존 후보·시험 결과는 비공개로 보존한다. 캐시 키는 입력 해시, 코드 해시, 도구 버전으로 구분한다. 캐시 만료 가능성을 명시하고 장기 보존이 필요한 승인된 산출물은 별도 비공개 저장소에 저장한다.
- 초기 준비부터 종료까지 단계별 로그 및 실행 ID 기록. 오류를 숨기거나 정상 처리로 치환하지 않는다.

## 1. 고정 실행 순서와 게이트
| 게이트 | 필수 실행 및 검사 | 통과 기준 |
|---|---|---|
| G00 입력/권한 | 원본 APK 및 split 전체, ABI, package/version/minSdk/targetSdk, SHA-256, 권한 범위, 대상 화면과 기능, 원본 시험 환경 기록 | 입력 일치, 필수 split 확보, 허용 범위 명확 |
| G01 원본 기준선 | ADB·apksigner·AAPT2·UI Automator로 원본 앱 각각 설치 및 허용 범위 내 시작/화면/기능 기록 | 원본별 설치 결과 및 기준선 확보; 원본 자체 실패는 별도 기록 |
| G02 구조 추출 | Androguard → JADX → Apktool → AAPT2 순차 사용. DEX 클래스/필드/메서드, 모든 바이너리 XML, ARSC, Manifest, assets, META-INF, JNI, 라이브러리 목록 | 원본별 전체 인벤토리와 추출 누락/오류 목록 확보 |
| G03 주소 설계 | Dexlib2/Baksmali, 클래스/패키지·리소스·파일명·authority·프로세스 충돌 분석, 원본별 매핑 표 작성 | 모든 주소에 소유권 부여, 공유/재배정 결정 명시, 중복·모호성 해결 |
| G04 DEX 연결 | Dexlib2 타입/상속/인터페이스/메서드/필드/레지스터 분석, Soot 또는 SootUp 호출 그래프 | 내부 참조 무결성, 잘못된 형변환/호출 후보 검토, 외부 플랫폼 참조 분리 |
| G05 XML–DEX | Apktool/AAPT2 + 전용 교차 검사, Android Lint WrongViewCast(완전한 소스 프로젝트 또는 재현용 최소 프로젝트) | 원본 소유권이 확정된 XML 클래스 태그/속성/실제 요구 타입 일치, 미해결 후보 0 |
| G06 리소스/테마 | AAPT2 + ARSC/AXML 검사기: 리소스 ID, 동적 패키지 참조표, style bag, parent, attr, config, include, drawable | 각 원본의 참조와 값 보존, 테마 상속 및 package mapping 일치, 런타임 테마 시험 계획 |
| G07 SPI/동적 로딩 | Dexlib2/JADX + 전용 검사기: META-INF/services, ServiceLoader 실제 인터페이스, provider 클래스·생성자·가시성·assignability, Class.forName, reflection, assets/config 및 리소스 문자열 | 등록 필요 여부를 원본 및 실제 호출 경로로 확인, 누락·오등록 해소; 단순 구현체 존재만으로 등록 금지 |
| G08 Manifest/초기화 | AAPT2/Apktool + FlowDroid: application, factory, provider, service, activity, alias, receiver, initializer, metadata, process, authority, intent-filter | 컴포넌트 타입/프로세스/초기화 경로 일치, 권한 및 exported 설정 보존 |
| G09 저장소/DB | SQLite/Room 스키마 비교: DB 파일명, 테이블, 인덱스, FK, identity hash, migration, preferences, 파일 경로 | 신규 및 업그레이드 시험 계획, 서로 다른 DB 소유권·스키마 격리, 무결성 검증 유지 |
| G10 JNI/ABI | readelf/LLVM + Ghidra: ELF machine, ABI, SONAME, DT_NEEDED, JNI_OnLoad, export 및 동적 등록/클래스 매핑 | 지원 ABI별 패키지/플랫폼 의존성 검증, 네이티브 주소 연결 확인; 에뮬레이터 ABI 한계 명시 |
| G11 변경 검토 | Diffoscope + 원본별 매핑 표: DEX, XML, ARSC, assets, META-INF, Manifest, SO | 허용 변경만 존재. 원본 대비 누락/추가/변경 수량과 근거 기록. 단순 전후 동일성은 원본 보존 증명이 아님 |
| G12 빌드/서명 | Smali/D8 등 실제 입력에 맞는 컴파일러, AAPT2, zipalign, apksigner | 컴파일/패키징 성공, 서명/정렬/패키지명/해시 확인, 일관된 허가된 QA 서명 전략 |
| G13 빌드 후 재검사 | G02~G11 적용 대상 재실행, 수정된 파일의 semantic diff, 기존 크래시 재현용 검사 | 원본 매핑 기준 미해결 필수 오류 0, 기존 회귀 검사 통과 |
| G14 런타임 | ART 검증/ADB install, 각 프로세스 순차 cold start, UI Automator 화면 탐색, Espresso(계측 테스트 구성 가능한 경우), logcat, DB 및 ABI 시험 | 실제 install 성공, 각 앱의 시작/화면 이동/기능 시험, crash/ANR 없음; 보호·로그인·네트워크 제한은 준수 |
| G15 인수 | 원본 대비 화면·기능 일대일 표, 테스트 결과, SHA-256, 서명 검증, APK 저장/링크 권한 확인 | 대상 범위 전부 통과하고 배포 권한 확인 시에만 최종 APK 링크 제공 |

## 2. 도구 실행 규칙 (기본 13종 + 전용 검사기)
순차 계획: Androguard, JADX, Apktool, AAPT2, Android Lint, Dexlib2/Baksmali, Soot/SootUp, FlowDroid, Ghidra/readelf, Diffoscope, 빌드/서명, ART/ADB, UI Automator, Espresso.
- Android Lint는 APK 자체에 소스 프로젝트 수준 검사를 보장하지 않는다. 규칙 존재 확인과 실제 검사 성공을 분리한다.
- Soot/FlowDroid는 난독화·reflection·native·동적 로딩을 모두 해결하지 못한다. 분석 범위와 실패를 기록한다.
- Ghidra는 native 분석이 필요한 경우 사용한다. ELF 목록만 확인한 상태를 Ghidra 분석 완료로 기록하지 않는다.
- ART verifier 및 Espresso는 실제 환경·계측 가능 조건을 확인한다. 지원되지 않으면 N/A 또는 BLOCKED와 대체 증거를 기록한다.
- 버전 고정, 공식 배포처, 해시 확인, 각 도구 exit code/검사 범위/실행 시간/출력 로그 기록. 설치만 성공해도 전체 분석 PASS로 처리하지 않는다.

## 3. 오류 유형별 자동 대응 규칙
| 오류 | 먼저 확인할 항목 | 허용된 수정 및 재검증 |
|---|---|---|
| ClassNotFound/NoSuchMethod/NoSuchField/VerifyError | DEX 소유권·descriptor·상속·호출·버전 | 정확한 매핑 및 호출 경로 수정 → G04/G11/G12/G13/G14 |
| ClassCastException | XML 생성 타입·DEX cast·상속 관계 | 단일 소유권이 입증된 클래스 참조만 수정 → G05/G11~G14 |
| InflateException/Failed to resolve attribute | style bag/parent/config, ARSC/AXML, package map | 원본 값·테마 유지하며 정확한 매핑 수정 → G06/G11~G14 |
| Missing Main dispatcher/ServiceConfigurationError | 실제 서비스 인터페이스/원본 등록/구현체/생성자·로드 경로 | 원본 등록과 실제 구현 확인 후 누락 등록 복구 → G07/G11~G14 |
| Room migration/SQLiteException | DB 이름·소유권·스키마·index·migration | DB 격리/정상 migration 복구; 검증 우회 금지 → G09/G11~G14 |
| UnsatisfiedLinkError | ABI·SO 의존성·JNI 클래스/시그니처 | 호환 ABI와 원본 JNI 연결 수정 → G10/G11~G14 |
| 초기화/Provider 충돌 | Manifest·authority·process·Application dispatch | 기존 정상 초기화 의미 보존, 소유권 기반 주소 분리 → G08/G11~G14 |
| 다운로드 401/403, 서명 불일치, 권한/보호 오류 | 권한·입력 유효성·공식 인증·정상 서명 | BLOCKED로 기록하고 권한 있는 입력/정상 서명 확보; 우회 금지 |

자동 수정 허용 조건: 단일 원본 소유권, 기존 클래스/리소스 존재, 정확한 매핑, 변경 범위 검증, 회귀 검사가 모두 충족되는 경우. 그 외는 원인 분석 및 명시적 검토 대상으로 분리. 인증/DRM/라이선스 및 무결성 보호 변경은 자동 수정 대상이 아니다.

## 4. 실행 및 반복 제어
1. 최초 입력 G00~G03을 완료하고 원본 인벤토리/매핑/기준선을 보존한다.
2. G04~G11을 순차 실행한다. 검출 결과를 결함 목록에 기록한다.
3. 근거 있는 수정만 수행한다. 패치가 실제 실패를 검출하는 회귀 검사와 연결되어야 한다.
4. G12~G14를 실행한다. 새 오류 발생 시 로그에서 최초 원인과 스택을 추출하고 해당 게이트로 돌아간다.
5. 수정 후 해당 게이트 및 G11~G14를 다시 수행한다. 전체 범위를 재검사하고 이전 성공 조건 회귀 여부를 확인한다.
6. 동일 실패·동일 패치를 무한 반복하지 않는다. 새로운 근거가 없으면 BLOCKED, 실패 원인과 필요한 조치를 기록한다.
7. G15 성공 전까지 FINAL PASS 및 최종 다운로드 링크 제공 금지. GitHub job success만으로 앱 완료 판정 금지.
8. 실행 중에는 API로 run/job/step 상태를 조회하고 상태 변화마다 보고한다. 실시간 로그 API 404이면 로그 미확인으로 표시하고 완료 후 다시 확인한다. 대화 밖 지속 감시는 실제로 구성된 CI/자동화 범위 내에서만 가능하다.

## 5. 모든 프로젝트의 필수 증거
- 입력 목록: 원본 파일별 SHA-256, split/ABI, package, version, 승인 범위.
- 매핑표: source_app, object_type, original_id/name, target_id/name, ownership, reason, verification.
- 게이트 기록: gate, tool/version, input_sha256, run_id/job_id, started_at/ended_at, exit_code, coverage, finding_count, status, evidence, next_action.
- 결함 목록: defect_id, source_app, observed_error, stack, proven_or_suspected, root_cause, patch_commit, regression_test, result.
- 화면/기능 인수표: original_app, screen_id, entry_path, expected, actual, result, evidence, limitations.
- APK 기록: sha256, size, signature verification, package, supported ABI, install result, startup result, download authorization.
- 보고 시 현재 작업과 이전 성공 결과 구분, 미실행/차단/부분 검증 및 새로 발생한 오류 명시. 필요 이상의 개인정보/비밀은 로그에 남기지 않는다.

## 6. 교보 통합 앱에서 검증된 근거
| 실제 사례 | 발견/검증 | 현재 한계 |
|---|---|---|
| DB 파일명 충돌 | DB 전용 패치 빌드 #47725866331 성공 | 전체 migration 시험 별도 필요 |
| 리소스 테마 참조 | #47766638193 매핑 패치/서명 성공, #47766866197 기존 테마 오류 이후 다음 오류 발생 | 전체 테마/화면 검증 필요 |
| XML–DEX 충돌 | #47798660773 실제 ContentFrameLayout cast 불일치 사전 검출 | Lint는 규칙 확인까지만 |
| XML 일괄 수정 | #47806675781 XML 180개, 클래스 참조 434건 수정, 해당 검사 범위 잔여 0, APK 설치 성공 | 새로운 Dispatcher 크래시 발생 |
| 서비스 로딩 | #47813101723 실제 q 인터페이스 및 U5.a 구현체 존재, META-INF/services 0개 확인 | 원본 등록/생성자 확인 및 복구·설치 시험 미완료 |
| Manifest/ELF | #47813007707 구성요소 174개, native 14개, ABI arm64-v8a, authority 중복 후보 0 | 전체 JNI/초기화 및 ABI 런타임 시험 미완료 |

현재 실증된 것은 일부 검사 및 자동 수정이다. 이 문서의 나머지 게이트는 앞으로 적용할 표준이며 아직 모두 자동화/검증된 것은 아니다. 다른 앱에 적용할 때 기존 성공 수치나 클래스 매핑을 복사하지 않고 각 앱에서 다시 산출한다.
