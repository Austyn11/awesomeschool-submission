"""교육 조회 API(공개). 공개 API는 뷰가 AllowAny를 명시한다.

자리만 있다. A 갈래가 내용을 채운다. 클래스 이름과 주소의 이름은 바꾸지 않는다.
"""

from rest_framework.views import APIView


class CourseListAPIView(APIView):
    """GET 공개된 교육 목록"""


class CourseDetailAPIView(APIView):
    """GET 교육 상세와 커리큘럼"""
