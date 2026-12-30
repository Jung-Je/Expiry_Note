# 진행 상황

마지막 업데이트: 2026-12-31

## 현재 상태

- MVP 기능 전 영역(백엔드 API, 웹 화면, 관리자 화면)을 구현했습니다.
- 2026-10에 AWS EC2에 배포해 운영했고, 지금은 서버를 내려 두었습니다. 자동 배포도 꺼 두어서 GitHub Actions에서 수동으로만 실행됩니다.
- 유료 플랜(베이직/프로) 결제는 구현했고 토스 테스트 키로 카드 등록 → 결제 → 관리자 환불까지 확인했습니다(2026-12-20). 사업자 등록 전이라 신규 가입은 `VITE_BILLING_ENABLED`로 막아 두었습니다.

## 완료한 작업

### 기능

- **회원**: 이메일 가입·로그인, 이메일 인증(재발송 포함), 비밀번호 찾기·변경, 카카오 로그인, 회원 탈퇴
- **만료 항목**: 등록·수정·삭제, 카테고리·상태·검색 필터, 요금제별 개수 제한(무료 5개, 베이직 15개, 프로 1,000개)
- **반복 결제**: 매월·매년 결제일 자동 넘김, 지난 결제 기록(`BillingPayment`), 달력·통계·"이번 달" 목록 계산
- **알림**: 만료·결제 전 인앱 알림, 스케줄러(`runscheduler`)로 매일 생성
- **결제/구독(토스페이먼츠)**: 카드 등록과 자동 결제, 업그레이드는 차액 결제, 다운그레이드는 다음 결제일에 적용(예약), 해지, 갱신 실패 시 무료 전환과 알림
- **관리자 화면**(`/admin/*`): 개요, 회원 관리(플랜 부여, 이메일 인증 처리, 재설정 메일), 결제 내역과 전액 환불, 문의 답변, 공지(인앱 알림), 작업 기록
- **화면**: 대시보드, 일정(달력 메모), 항목, 통계, 설정, 다크 모드, 장부 느낌으로 UI 리프레시(2026-12)
- **배포**: EC2 한 대에 Docker Compose(PostgreSQL, Redis, Django, 스케줄러, Caddy), GitHub Actions로 CI와 배포

### 보안 점검(2026-12)

- 알려진 취약점이 있는 의존성 업데이트(Django 5.2 LTS, DRF, axios 등)
- 플랜을 바꿔 결제를 피하던 문제: 업그레이드는 차액 결제, 다운그레이드는 예약
- 동시에 온 결제 요청이 두 번 청구되지 않게 구독 행 잠금
- Django admin 로그인과 API 로그인에 IP별·계정별 실패 횟수 제한
- 카카오 로그인 `state` 확인(로그인 CSRF 방지), 카카오가 이상한 응답을 줘도 500 대신 로그인 실패 처리
- prod에서 `SECRET_KEY`/`JWT_SIGNING_KEY`가 기본값이거나 약하면 서버가 뜨지 않게 막음
- 문의·답변 5000자, 항목 메모 2000자, 프로 항목 1000개 상한
- 탈퇴 전에 비밀번호 다시 확인(카카오로만 가입한 계정은 제외)
- `Caddyfile.example`에 보안 헤더와 CSP(Report-Only)
- 운영 빌드에 CSP를 실제로 막는 모드로 붙여 로컬에서 점검(2026-12-31): 폰트·카카오 SDK·토스 카드 등록 창·폼·통계 위반 0건. 휴대폰 카카오톡 앱 로그인에 필요한 `kauth.kakao.com`을 `connect-src`에 추가하고, zod의 `eval` 확인을 꺼서 콘솔에 가짜 위반이 찍히지 않게 함

### 프로 항목 상한 표시(2026-12)

- 화면과 안내 문구의 "무제한"을 실제 상한인 1,000개로 바꾸고, 구독 API의 `item_limit`도 `null` 대신 `1000`을 내려줌. 숫자를 바꾸려면 `PRO_ITEM_HARD_LIMIT`과 함께 `SettingsPage.tsx`, `UserCells.tsx`의 문구도 수정
- 항목을 추가하거나 삭제해도 사이드바 사용량이 새로고침 전까지 그대로이던 문제 수정
- 무료·베이직·프로 상한 차단과 안내 문구, 관리자 요금제 변경 창을 로컬 브라우저에서 확인(2026-12-29)

## 남은 작업

1~5번은 서버를 다시 올릴 때 순서대로 합니다.

1. **서버 `.env.prod` 확인**: `DJANGO_SECRET_KEY`와 `JWT_SIGNING_KEY`가 50자 이상의 무작위 값인지, `DJANGO_SECURE_SSL_REDIRECT`·`DJANGO_SESSION_COOKIE_SECURE`·`DJANGO_CSRF_COOKIE_SECURE`·`JWT_REFRESH_COOKIE_SECURE`가 `False`로 꺼져 있지 않은지 확인합니다. 키가 약하면 서버가 뜨지 않습니다.
2. **서버 `Caddyfile`에 보안 헤더 옮기기**: 서버의 `Caddyfile`은 git에 없어서 `Caddyfile.example`의 헤더 부분을 직접 옮깁니다(`api.example.com`은 실제 API 도메인으로). `Deploy backend`는 `Caddyfile`만 바뀌면 Caddy를 다시 띄우지 않으므로 서버에서 `docker compose -f docker-compose.prod.yml restart caddy`를 실행합니다.
3. **재배포**: GitHub Actions에서 `Deploy backend` 워크플로를 먼저, `Deploy frontend`를 나중에 수동으로 실행합니다. 새 프론트가 예전 백엔드의 `item_limit: null`을 받으면 프로 사용자 화면에서 오류가 납니다.
4. **배포 후 카카오 로그인 확인**: `state`를 추가했으니 실제 카카오 로그인이 PC와 휴대폰(카카오톡 앱으로 로그인)에서 되는지 봅니다. 휴대폰은 로컬에서 확인하지 못했습니다.
5. **CSP 켜기**: 3번 뒤 카카오 로그인·카드 등록·폰트를 써 보고 브라우저 콘솔에 CSP 위반이 없으면 `Content-Security-Policy-Report-Only`를 `Content-Security-Policy`로 바꿉니다. `frontend/index.html`의 인라인 테마 스크립트를 고치면 해시도 바꿔야 합니다(`frontend/tests/csp.test.ts`가 확인).
6. **유료 결제 오픈**: 사업자 등록 후
   1. 서버 `backend/.envs/.env.prod`의 `TOSS_CLIENT_KEY`/`TOSS_SECRET_KEY`를 운영 키로 바꾸고 백엔드를 다시 띄웁니다.
   2. GitHub Secrets에 `VITE_TOSS_CLIENT_KEY`(운영 클라이언트 키), Variables에 `VITE_BILLING_ENABLED=true`를 넣습니다.
   3. `Deploy frontend` 워크플로를 실행합니다.
   4. 소액으로 카드 등록 → 결제 → 관리자 환불을 한 번 확인합니다.
7. **이메일 서비스 교체 검토**: Gmail SMTP 일일 한도(약 500통)에 가까워지면 SendGrid/Resend/SES로 바꿉니다. `EMAIL_*` 환경 변수만 바꾸면 됩니다.
8. **출시 이후로 미룬 것**: 가족 공유.
9. **범위에서 뺀 것**(2026-10-14 결정): 모바일 앱과 실제 푸시 발송(FCM/APNs). 소셜 로그인은 카카오 하나만 지원합니다(2026-12-31 결정).
