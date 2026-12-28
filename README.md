# 만료노트

> 구독, 계약, 보증, 멤버십처럼 놓치기 쉬운 만료일과 결제일을 한곳에서 관리하고 미리 알림받는 웹 서비스

> **현재 상태**: 2026년 10월 AWS EC2에 배포해 운영했고, 지금은 서버를 내려 두었습니다. 유료 플랜 결제는 구현과 테스트 결제 검증까지 마쳤지만, 사업자 등록 전이라 신규 가입은 막아 두었습니다.

## 소개

정기 구독 결제일, 계약 갱신일, 제품 보증 만료일은 여러 서비스와 문서에 흩어져 있어 한 번에 확인하기 어렵습니다. 그러다 보니 쓰지 않는 구독이 자동 결제되거나 갱신 시기를 놓치기 쉽습니다.

만료노트는 이런 일정을 한곳에 모아 달력과 통계로 보여 주고, 원하는 시점에 알림을 보내 줍니다. 웹 서비스라 PC와 휴대폰 어디서든 쓸 수 있습니다.

## 기술 스택

**백엔드**

![Python 3.12](https://img.shields.io/badge/Python_3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Django 5.2](https://img.shields.io/badge/Django_5.2-092E20?style=for-the-badge&logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF-A30000?style=for-the-badge&logo=django&logoColor=white)
![SimpleJWT](https://img.shields.io/badge/SimpleJWT-000000?style=for-the-badge&logo=jsonwebtokens&logoColor=white)
![APScheduler](https://img.shields.io/badge/APScheduler-4B5563?style=for-the-badge)
![Gunicorn](https://img.shields.io/badge/Gunicorn-499848?style=for-the-badge&logo=gunicorn&logoColor=white)
![uv](https://img.shields.io/badge/uv-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)

**프론트엔드**

![React 19](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![Tailwind CSS 4](https://img.shields.io/badge/Tailwind_CSS_4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![React Router](https://img.shields.io/badge/React_Router-CA4245?style=for-the-badge&logo=reactrouter&logoColor=white)
![TanStack Query](https://img.shields.io/badge/TanStack_Query-FF4154?style=for-the-badge&logo=reactquery&logoColor=white)
![React Hook Form](https://img.shields.io/badge/React_Hook_Form-EC5990?style=for-the-badge&logo=reacthookform&logoColor=white)
![Zod](https://img.shields.io/badge/Zod-3E67B1?style=for-the-badge&logo=zod&logoColor=white)
![Recharts](https://img.shields.io/badge/Recharts-22B5BF?style=for-the-badge)

**데이터**

![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis 7](https://img.shields.io/badge/Redis_7-DC382D?style=for-the-badge&logo=redis&logoColor=white)

**인프라**

![AWS EC2](https://img.shields.io/badge/AWS_EC2-FF9900?style=for-the-badge)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Caddy](https://img.shields.io/badge/Caddy-1F88C0?style=for-the-badge&logo=caddy&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white)

**외부 서비스**

![Kakao Login](https://img.shields.io/badge/Kakao_Login-FFCD00?style=for-the-badge&logo=kakaotalk&logoColor=000000)
![Toss Payments](https://img.shields.io/badge/Toss_Payments-0064FF?style=for-the-badge)
![Gmail SMTP](https://img.shields.io/badge/Gmail_SMTP-EA4335?style=for-the-badge&logo=gmail&logoColor=white)

## 주요 기능

**사용자**

- **회원 인증**: 이메일 가입·로그인, 이메일 인증, 비밀번호 재설정, 카카오 로그인
- **만료 항목 관리**: 등록·수정·삭제, 유형별 분류, 검색·필터, 해지 페이지 링크와 해지 완료 표시
- **반복 결제**: 매월·매년 항목은 결제일이 지나면 결제를 기록하고 다음 결제일로 자동으로 넘김
- **일정**: 월별 달력, 날짜별 항목과 메모
- **알림**: 항목별 알림 시점 설정, 만료·결제 예정 인앱 알림, 문의 답변·공지 알림
- **통계**: 월별 고정비, 카테고리별 지출, 만료 예정 항목
- **설정**: 프로필, 화면 테마(라이트/다크), 1:1 문의, 요금제, 비밀번호 변경, 회원 탈퇴

**관리자**(`is_staff` 전용)

- 개요 대시보드(회원·구독·매출, 미답변 문의)
- 회원 목록·상세, 계정 비활성화, 결제 없이 요금제 부여
- 전체 결제 내역(상태·회원 검색), 결제 환불, 문의 답변, 공지 발송, 작업 기록

**요금제**: 플랜마다 다른 건 등록할 수 있는 항목 개수뿐이고, 알림·일정·통계는 모든 플랜에서 같습니다.

| 플랜 | 가격 | 항목 개수 |
| --- | --- | --- |
| 무료 | 0원 | 5개 |
| 베이직 | 월 4,900원 | 15개 |
| 프로 | 월 9,900원 | 1,000개 |

## 아키텍처

```mermaid
flowchart LR
    user(["👤 사용자<br/>브라우저"])
    gha["GitHub Actions<br/>CI · 배포"]

    subgraph ec2["AWS EC2 · Docker Compose"]
        caddy["Caddy<br/>HTTPS ·<br/>리버스 프록시"]
        spa["React SPA<br/>정적 파일"]
        api["Django + DRF<br/>gunicorn"]
        scheduler["Scheduler<br/>APScheduler"]
        db[("PostgreSQL")]
        redis[("Redis")]
    end

    subgraph ext["외부 서비스"]
        kakao["카카오 로그인"]
        toss["토스페이먼츠"]
        gmail["Gmail SMTP"]
    end

    user -- "HTTPS" --> caddy
    caddy -- "example.com" --> spa
    caddy -- "api.example.com" --> api
    api --> db
    api --> redis
    scheduler --> db
    api --> kakao
    api --> toss
    api --> gmail
    scheduler -- "구독 갱신 청구" --> toss
    gha -. "배포 (SSH · scp)" .-> ec2
```

- 프론트엔드(SPA)와 백엔드(REST API)는 완전히 분리되어 `/api/v1/`로만 통신합니다.
- 스케줄러는 웹 서버와 별개 컨테이너로 돌며 결제일 넘김, 구독 갱신, 알림 생성, 토큰 정리를 맡습니다. 시작할 때 놓친 작업을 따라잡습니다.
- 배포는 GitHub Actions가 바뀐 쪽(백엔드/프론트엔드)만 서버에 올립니다. 지금은 서버를 내려 두어 `main` 머지 시 자동 배포를 꺼 두었고, Actions 탭에서 수동으로 실행합니다.

### 신경 쓴 부분

- **토큰 보안**: access token은 메모리에만, refresh token은 JS가 읽을 수 없는 httpOnly 쿠키로만 주고받습니다. 재발급마다 refresh를 교체하고, 비밀번호 변경·탈퇴 시 모든 세션을 끊습니다.
  → [`cookies.py`](backend/apps/accounts/cookies.py), [`token_revocation.py`](backend/apps/accounts/services/token_revocation.py), [`tokenStorage.ts`](frontend/src/features/auth/tokenStorage.ts), [`api.ts`](frontend/src/lib/api.ts)
- **시크릿은 백엔드에만**: 카카오 토큰 교환과 토스 빌링키 발급·결제 승인은 전부 백엔드가 합니다. 프론트는 공개 키와 1회용 코드만 다룹니다.
  → [`kakao.py`](backend/apps/accounts/services/kakao.py), [`toss.py`](backend/apps/billing/services/toss.py)
- **반복 결제 계산**: 지난 결제는 그때 금액으로 기록해 두고, 앞으로의 결제만 주기대로 계산합니다. 결제일을 바꾸거나 해지했다 다시 켜도 지난 통계가 바뀌지 않습니다.
  → [`recurring.py`](backend/apps/items/services/recurring.py), [`occurrences.py`](backend/apps/items/services/occurrences.py)
- **외부 결제 API와 트랜잭션 분리**: 느린 토스 API 호출을 DB 트랜잭션 밖에 두고 단계마다 커밋합니다.
  → [`subscription.py`](backend/apps/billing/services/subscription.py)

진행 상황과 남은 작업은 [`docs/progress.md`](docs/progress.md)에 있습니다.

## 시작하기

### 필요한 것

- Python 3.12, [uv](https://docs.astral.sh/uv/)
- Node.js 22
- PostgreSQL (로컬 설치, `expiry_note_dev` 데이터베이스)
- Redis (선택, 통계 캐시용. 없어도 동작)

### 설치와 실행

```bash
git clone https://github.com/Jung-Je/Expiry_Note.git
cd Expiry_Note

# 1. 환경 변수 파일 만들기 (git에 없음)
#    backend/.envs/.env.dev:  DJANGO_SECRET_KEY, DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT,
#                             CORS_ALLOWED_ORIGINS, FRONTEND_URL, (선택) KAKAO_*, TOSS_*, EMAIL_*
#                             — 읽는 키 전체는 backend/config/settings/base.py
#    frontend/.envs/.env.dev: VITE_API_BASE_URL=http://localhost:8001/api/v1,
#                             (선택) VITE_KAKAO_JS_KEY, VITE_TOSS_CLIENT_KEY, VITE_BILLING_ENABLED

# 2. 개발용 데이터베이스 만들기 (DB 계정은 backend/.envs/.env.dev의 DB_USER와 같게)
createdb expiry_note_dev

# 3. 의존성 설치와 마이그레이션
(cd backend && uv sync && uv run python manage.py migrate)
(cd frontend && npm install)

# 4. 백엔드와 프론트엔드 개발 서버를 함께 실행 (Ctrl+C로 같이 종료)
scripts/dev.sh
```

브라우저에서 http://localhost:5173 을 엽니다. 백엔드는 http://localhost:8001 에서 실행됩니다.

카카오 로그인, 결제, 실제 메일 발송은 각각 API 키가 있어야 동작합니다. 키가 없어도 이메일 가입과 나머지 기능은 쓸 수 있고, 메일은 백엔드 콘솔에 출력됩니다.

## 테스트와 검사

```bash
scripts/check-all.sh          # 백엔드 포맷팅·린트·Django check + 프론트엔드 린트
scripts/test.sh               # 백엔드 테스트 + 커버리지 (pytest)
(cd frontend && npm run test) # 프론트엔드 테스트 (vitest)
(cd frontend && npm run build) # 타입 검사 + 프로덕션 빌드
```

같은 검사가 push와 PR마다 [GitHub Actions](.github/workflows/ci.yml)에서 실행됩니다.

## 배포

운영 서버 한 대에 Docker Compose로 PostgreSQL, Redis, Django, 스케줄러, Caddy를 함께 올립니다. 서버에는 `backend/.envs/.env.prod`와 `Caddyfile`(`Caddyfile.example` 복사)을 직접 만들고 `docker compose -f docker-compose.prod.yml up -d --build`로 띄웁니다. 프론트는 `Deploy frontend` 워크플로가 빌드해 서버로 올립니다.

## 프로젝트 구조

```
Expiry_Note/
├── backend/                 # Django + DRF API 서버
├── frontend/                # React + Vite SPA
├── docs/
│   └── progress.md          # 진행 상황과 남은 작업
├── scripts/                 # dev.sh, check-all.sh 등 개발용 스크립트
├── docker-compose.prod.yml  # 운영 배포용 Compose
└── Caddyfile.example        # 운영용 Caddy 설정 템플릿
```

## 로드맵

- [ ] 유료 플랜 오픈 (사업자 등록 후 토스페이먼츠 운영 키 적용)
- [ ] Google 소셜 로그인
- [ ] 가족 공유 (그룹 초대, 공유 항목, 구성원별 권한, 공동 알림)

모바일 앱과 푸시 알림은 현재 범위에서 제외했습니다.

## 디자인

화면 설계와 화면별 상태는 [Figma](https://www.figma.com/design/W3MU0kZe0M2gjfsyGrAV84)에서 관리합니다. 초기에 함께 그린 모바일 앱 화면도 있지만, 현재는 웹만 운영합니다.

## 기여하기

1. `main`에서 브랜치를 만듭니다 (`feature/…`, `fix/…`, `docs/…`).
2. 커밋 전에 `scripts/check-all.sh`를 실행합니다.
3. 커밋 메시지는 이모지 + 한국어 요약 형식을 씁니다 (예: `🐛 반복 결제가 두 번 잡히던 문제 수정`).
4. `main`으로 PR을 열고, CI 통과를 확인한 뒤 머지합니다.

## 라이선스

[MIT](LICENSE)
