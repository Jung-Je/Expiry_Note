from rest_framework import serializers

from apps.accounts.models import User


class AdminUserSerializer(serializers.ModelSerializer):
    """관리자 화면의 회원 목록/상세.

    is_active만 쓸 수 있다. 나머지는 사용자가 바꾸는 값이라 관리자가 덮어쓰지 않는다.
    """

    # 구독 행은 처음 조회할 때 생겨서 없을 수 있고, 그러면 무료다.
    plan = serializers.SerializerMethodField()
    plan_period_end = serializers.SerializerMethodField()
    is_plan_admin_granted = serializers.SerializerMethodField()
    # 카카오로 가입해 비밀번호가 없는 계정은 재설정 메일을 보낼 수 없다.
    has_password = serializers.SerializerMethodField()
    # 카카오 가짜 주소면 false. 이메일 인증 처리 버튼을 숨기는 데 쓴다.
    can_receive_email = serializers.BooleanField(source="has_real_email", read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "name",
            "is_active",
            "is_staff",
            "is_email_verified",
            "signup_source",
            "date_joined",
            "plan",
            "plan_period_end",
            "is_plan_admin_granted",
            "has_password",
            "can_receive_email",
        ]
        # is_staff는 조회만 한다(프론트가 관리자 계정의 비활성화 버튼을 숨기는 데 씀).
        read_only_fields = [
            "id",
            "email",
            "name",
            "is_staff",
            "is_email_verified",
            "signup_source",
            "date_joined",
        ]

    def get_plan(self, obj: User) -> str:
        subscription = getattr(obj, "subscription", None)
        return subscription.plan if subscription else "free"

    def get_plan_period_end(self, obj: User):
        subscription = getattr(obj, "subscription", None)
        return subscription.current_period_end if subscription else None

    def get_is_plan_admin_granted(self, obj: User) -> bool:
        subscription = getattr(obj, "subscription", None)
        return subscription.is_admin_granted if subscription else False

    def get_has_password(self, obj: User) -> bool:
        return obj.has_usable_password()
