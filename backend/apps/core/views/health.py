from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """API가 떠 있는지 확인하는 liveness 체크. 자동 배포 확인에도 쓴다."""
    return Response({"status": "ok"})
