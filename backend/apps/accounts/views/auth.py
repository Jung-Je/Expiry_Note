import logging
from smtplib import SMTPException

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView as BaseTokenRefreshView

from apps.accounts.cookies import clear_refresh_cookie, set_refresh_cookie
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    CookieTokenRefreshSerializer,
    EmailTokenObtainPairSerializer,
    EmailVerificationConfirmSerializer,
    KakaoLoginSerializer,
    LogoutSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    SignupSerializer,
    UpdateProfileSerializer,
    UserSerializer,
)
from apps.accounts.services import (
    CannotResendVerification,
    InactiveKakaoUser,
    InvalidCurrentPassword,
    InvalidKakaoCode,
    InvalidKakaoToken,
    InvalidResetToken,
    InvalidVerificationToken,
    UnverifiedEmailAccountExists,
    change_password,
    confirm_password_reset,
    exchange_kakao_code,
    get_or_create_kakao_user,
    request_password_reset,
    resend_verification_email,
    signup,
    verify_email,
    withdraw,
)
from apps.core.services.login_failures import (
    API_LOGIN_SCOPE,
    account_key,
    clear_failures,
    record_failure,
    seconds_blocked,
)

logger = logging.getLogger(__name__)


class SignupView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth-signup"

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = signup(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            name=serializer.validated_data["name"],
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    """이메일 로그인.

    throttle_scope는 시도를 IP별로만 센다. IP를 바꿔 가며 한 계정을 노리는 대입을 막으려고
    계정별 실패도 세서, 너무 많이 틀리면 비밀번호를 확인하지 않고 429를 준다.
    """

    permission_classes = [AllowAny]
    serializer_class = EmailTokenObtainPairSerializer
    throttle_scope = "auth-login"

    def post(self, request, *args, **kwargs):
        data = request.data if hasattr(request.data, "get") else {}
        failure_key = account_key(API_LOGIN_SCOPE, data.get("email"))
        if failure_key:
            wait = seconds_blocked([failure_key], limit=settings.LOGIN_ACCOUNT_FAILURE_LIMIT)
            if wait is not None:
                raise Throttled(wait=wait)

        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            if failure_key:
                record_failure(
                    [failure_key], window_seconds=settings.LOGIN_ACCOUNT_FAILURE_WINDOW_SECONDS
                )
            raise
        if failure_key:
            clear_failures([failure_key])

        refresh = response.data.pop("refresh", None)
        if refresh:
            set_refresh_cookie(response, refresh)
        return response


class TokenRefreshView(BaseTokenRefreshView):
    """refresh를 httpOnly 쿠키에서 읽고, 새 refresh도 쿠키로 심는다(바디엔 access만)."""

    serializer_class = CookieTokenRefreshSerializer
    throttle_scope = "auth-token-refresh"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        refresh = response.data.pop("refresh", None)
        if refresh:
            set_refresh_cookie(response, refresh)
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UpdateProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data)

    def get_throttles(self):
        # 탈퇴는 비밀번호를 확인하므로 비밀번호 변경과 같은 한도로 대입 시도를 막는다.
        if self.request.method == "DELETE":
            self.throttle_scope = "auth-password-change"
        return super().get_throttles()

    def delete(self, request):
        # 로그인된 탭이나 새어 나간 access token만으로 계정을 지우지 못하게 비밀번호를 다시
        # 확인한다. 카카오로만 가입해 비밀번호가 없는 계정은 확인할 값이 없어 그대로 둔다.
        if request.user.has_usable_password():
            password = request.data.get("password")
            if not isinstance(password, str) or not request.user.check_password(password):
                return Response(
                    {"detail": "비밀번호가 올바르지 않습니다."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        withdraw(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "auth-password-change"

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            change_password(request.user, **serializer.validated_data)
        except InvalidCurrentPassword:
            return Response(
                {"detail": "현재 비밀번호가 올바르지 않습니다."}, status=status.HTTP_400_BAD_REQUEST
            )
        response = Response({"detail": "비밀번호가 변경되었습니다."})
        # 모든 refresh token을 끊었으므로 지금 기기에는 새로 준다. 안 주면 새로고침할 때
        # 이 기기도 로그아웃된다.
        set_refresh_cookie(response, str(RefreshToken.for_user(request.user)))
        return response


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw_refresh = serializer.validated_data.get("refresh") or request.COOKIES.get(
            settings.JWT_REFRESH_COOKIE_NAME, ""
        )
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except TokenError:
                return Response(
                    {"detail": "유효하지 않은 토큰입니다."}, status=status.HTTP_400_BAD_REQUEST
                )
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class EmailVerificationConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth-email-verify"

    def post(self, request):
        serializer = EmailVerificationConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = verify_email(**serializer.validated_data)
        except InvalidVerificationToken:
            return Response(
                {"detail": "유효하지 않거나 만료된 인증 링크입니다."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(UserSerializer(user).data)


class EmailVerificationResendView(APIView):
    """로그인한 회원이 인증 메일을 다시 받는다. 이미 인증했거나 메일을 받을 수 없는 계정은 400."""

    permission_classes = [IsAuthenticated]
    throttle_scope = "auth-email-verify-resend"

    def post(self, request):
        try:
            resend_verification_email(request.user)
        except CannotResendVerification as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except (SMTPException, OSError):
            logger.exception("인증 메일 재발송 실패 (user_id=%s)", request.user.pk)
            return Response(
                {"detail": "메일을 보내지 못했습니다. 잠시 후 다시 시도해주세요."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth-password-reset-request"

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_password_reset(email=serializer.validated_data["email"])
        # 가입 여부를 노출하지 않게 항상 같은 응답을 준다.
        return Response({"detail": "비밀번호 재설정 메일을 보냈습니다."})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth-password-reset-confirm"

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            confirm_password_reset(
                uid=serializer.validated_data["uid"],
                token=serializer.validated_data["token"],
                new_password=serializer.validated_data["new_password"],
            )
        except InvalidResetToken:
            return Response(
                {"detail": "유효하지 않거나 만료된 링크입니다."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({"detail": "비밀번호가 재설정되었습니다."})


class KakaoLoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth-kakao-login"

    def post(self, request):
        serializer = KakaoLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            access_token = exchange_kakao_code(
                code=serializer.validated_data["code"],
                redirect_uri=serializer.validated_data["redirect_uri"],
            )
            user = get_or_create_kakao_user(access_token)
        except (InvalidKakaoCode, InvalidKakaoToken):
            return Response(
                {"detail": "카카오 로그인에 실패했습니다. 다시 시도해주세요."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except InactiveKakaoUser:
            # 401이면 프론트가 access 만료로 보고 재발급을 시도해서 403으로 준다.
            return Response(
                {"detail": "비활성화된 계정입니다. 관리자에게 문의해주세요."},
                status=status.HTTP_403_FORBIDDEN,
            )
        except UnverifiedEmailAccountExists:
            return Response(
                {
                    "detail": "이 이메일로 가입한 계정이 있지만 이메일 인증이 안 되어 있어요. "
                    "비밀번호 재설정으로 이메일을 확인한 뒤 로그인해서 인증을 마치면 "
                    "카카오로도 로그인할 수 있어요."
                },
                status=status.HTTP_409_CONFLICT,
            )
        refresh = RefreshToken.for_user(user)
        response = Response(
            {
                "access": str(refresh.access_token),
                "user": UserSerializer(user).data,
            }
        )
        set_refresh_cookie(response, str(refresh))
        return response
