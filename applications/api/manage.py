"""담당자 전용 신청 API.

자리만 있다. B 갈래가 내용을 채운다. 클래스 이름과 주소의 이름은 바꾸지 않는다.
"""

from rest_framework.views import APIView


class ApplicationListAPIView(APIView):
    """GET 신청 목록"""


class ApplicationDetailAPIView(APIView):
    """GET 상세, PATCH 수정과 상태 변경, DELETE 삭제"""


class ApplicationNoticeAPIView(APIView):
    """POST 안내 수동 발송 요청"""


class ApplicationBulkNoticeAPIView(APIView):
    """POST 여러 건 수동 발송 요청"""
