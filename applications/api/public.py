"""신청 접수 API(공개). 공개 API는 뷰가 AllowAny를 명시한다.

자리만 있다. A 갈래가 내용을 채운다. 클래스 이름과 주소의 이름은 바꾸지 않는다.
"""

from rest_framework.views import APIView


class ApplicationCreateAPIView(APIView):
    """POST 신청 접수"""
