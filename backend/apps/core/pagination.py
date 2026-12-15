from rest_framework.pagination import PageNumberPagination


class AdminPagination(PageNumberPagination):
    """관리자 화면 목록의 페이지 나누기.

    사용자 목록은 요금제로 건수가 제한되지만 관리자 목록은 전체 회원이라 계속 늘어난다.
    """

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_page_number(self, request, paginator):
        """범위를 벗어난 페이지는 404 대신 가장 가까운 페이지로 맞춘다.

        마지막 페이지의 한 건이 필터에서 빠지면(미답변 문의에 답변) 보던 페이지가 사라져서,
        오류 대신 남은 마지막 페이지를 보여 준다.
        """
        raw = request.query_params.get(self.page_query_param, 1)
        try:
            number = int(raw)
        except (TypeError, ValueError):
            return 1
        return min(max(number, 1), paginator.num_pages)
