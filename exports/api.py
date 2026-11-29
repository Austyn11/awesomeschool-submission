"""내보내기 API(담당자 전용).

자리만 있다. D 갈래가 내용을 채운다. 클래스 이름과 주소의 이름은 바꾸지 않는다.
"""

from rest_framework.views import APIView


class ApplicationCsvExportView(APIView):
    """GET 지금의 필터 결과를 CSV로 내려받기"""


class ExportJobCreateAPIView(APIView):
    """POST Sheets 내보내기 작업 생성"""


class ExportJobDetailAPIView(APIView):
    """GET Sheets 내보내기 작업의 상태"""
