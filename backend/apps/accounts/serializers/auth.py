from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.models.user import PLACEHOLDER_EMAIL_DOMAIN


class UserSerializer(serializers.ModelSerializer):
    # 카카오 가짜 주소면 false. 인증 메일 재발송 버튼을 숨기는 데 쓴다.
    can_receive_email = serializers.BooleanField(source="has_real_email", read_only=True)
    # 카카오로만 가입해 비밀번호가 없으면 false. 탈퇴 때 비밀번호를 물을지 정한다.
    has_password = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "name",
            "is_staff",
            "is_email_verified",
            "signup_source",
            "date_joined",
            "can_receive_email",
            "has_password",
        ]
        read_only_fields = fields

    def get_has_password(self, obj: User) -> bool:
        return obj.has_usable_password()


class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    password_confirm = serializers.CharField(write_only=True)
    name = serializers.CharField(max_length=50)

    def validate_email(self, value: str) -> str:
        # 카카오 가짜 주소를 먼저 가져가면 그 카카오 사용자가 이메일 중복으로 가입하지 못한다.
        if value.lower().endswith(f"@{PLACEHOLDER_EMAIL_DOMAIN}"):
            raise serializers.ValidationError("사용할 수 없는 이메일입니다.")
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("이미 가입된 이메일입니다.")
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "비밀번호가 일치하지 않습니다."})
        validate_password(attrs["password"])
        return attrs


class EmailVerificationConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value


class KakaoLoginSerializer(serializers.Serializer):
    code = serializers.CharField()
    # authorize() 때 쓴 redirect_uri와 정확히 같아야 카카오가 받아 준다.
    redirect_uri = serializers.CharField()


class UpdateProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["name"]


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value


class LogoutSerializer(serializers.Serializer):
    # 바디에 없으면 뷰가 쿠키 값을 쓴다.
    refresh = serializers.CharField(required=False)
