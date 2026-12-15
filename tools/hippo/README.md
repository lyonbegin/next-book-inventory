# Hippo 5.6.1 v7 정적 검증 — 이메일/SMS 인증 계약 불일치

## 기준
- APK SHA-256: `14e806a440f0809c6e79068436ded808caef127cd6e053eaa4cd142591d339c9`
- 빌드 도구 기준 커밋: `d00d609303d4837eece72d1251b003e78327d1a4`
- 도구 export Actions: [49336657050](https://github.com/lyonbegin/next-book-inventory/actions/runs/49336657050) (success; APK 빌드/실행 결과가 아님).

## 실제 APK 정적 검증 결과
| 검사 | 결과 |
|---|---|
| 기존 계정 서비스가 mobile·code 인자를 요구 | 확인 |
| 기존 ViewModel이 phoneNumber를 전달 | 확인 |
| 기존 서버 요청이 mobile·code 필드를 사용 | 확인 |
| 기존 계정 요청은 SMS 로그인 | 확인 |
| 추가된 이메일 OTP는 단말에서 비교 | 확인 |
| UI가 동일 이메일 주소와 번호를 Bridge에 전달 | 확인 |
| Bridge가 기존 SMS 로그인 함수를 호출 | 확인 |
| v5 Java 소스가 email·code를 그대로 전달 | 확인 |
| v5 성공 시험은 모의 콜백 | 확인 |

9/9 정적 검사 완료. 기존 서버가 이메일 인증을 받아들이는지, 실제 회원가입/로그인이 성공하는지 검증한 것은 아님.

## 판단
1003 전화번호 오류는 이메일 주소를 mobile 인자에 넣은 계약 불일치와 일치한다. 네트워크 진단 개선은 이 계약을 변경하지 않는다. 이메일 인증이 별도 서버에서 승인되고 그 서버가 실제 계정 세션을 발급하는 공식 연동 방법이 있어야 로그인 완료 상태로 전환할 수 있다. 단말 이메일 OTP 확인만으로 기존 서버의 인증 성공을 주장할 수 없다.

## 재현
```bash
python3 tools/hippo/audit_v7_contract.py /path/to/v7.apk \
  --baksmali-classpath '/path/to/smali/*' \
  --v5-source-zip /path/to/v5-source.zip
```

이 검사는 네트워크에 접속하지 않고 APK를 변경·재서명하지 않는다. APK, 기존 소스 및 발신 자격증명, 개인 서명키는 이 공개 저장소에 올리지 않았다. 실제 단말 시험 및 서버 검증은 별도 진행 필요.
