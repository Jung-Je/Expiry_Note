/**
 * 신규 유료 구독(무료 → 베이직/프로)을 받을지. 빌드할 때 `VITE_BILLING_ENABLED=true`여야 열린다.
 *
 * 사업자 등록 전이라 토스 운영 키가 없어서 기본은 닫아 둔다. 닫혀 있으면 요금제 카드의 "시작하기"가
 * "준비 중"으로 바뀐다. 이미 결제 중인 회원의 플랜 변경·해지와 관리자가 부여한 플랜은 영향을 받지 않는다.
 * 열 때는 이 값과 `VITE_TOSS_CLIENT_KEY`(운영 클라이언트 키)를 함께 넣는다.
 */
export const isBillingOpen = import.meta.env.VITE_BILLING_ENABLED === 'true'
