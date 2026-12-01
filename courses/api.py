"""교육 조회 API(공개). 공개 API는 뷰가 AllowAny를 명시한다.

공개된 교육만 보인다. 공개되지 않은 교육은 없는 교육과 같은 404다(docs/spec.md 4절).
"""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.serializers import ErrorSerializer

from .models import Course
from .serializers import CourseDetailSerializer, CourseListSerializer


class CourseListAPIView(APIView):
    """GET 공개된 교육 목록"""

    permission_classes = [AllowAny]

    @extend_schema(
        summary="공개된 교육 목록",
        description="공개된 교육을 모두 돌려준다. 페이지를 나누지 않는다.",
        responses={200: CourseListSerializer(many=True)},
    )
    def get(self, request):
        courses = Course.objects.published()
        serializer = CourseListSerializer(courses, many=True, context={"request": request})
        return Response(serializer.data)


class CourseDetailAPIView(APIView):
    """GET 교육 상세와 커리큘럼"""

    permission_classes = [AllowAny]

    @extend_schema(
        summary="교육 상세와 커리큘럼",
        description="공개되지 않은 교육은 없는 교육과 같은 404다.",
        responses={200: CourseDetailSerializer, 404: ErrorSerializer},
    )
    def get(self, request, slug):
        course = get_object_or_404(
            Course.objects.published().prefetch_related("curriculum_items"), slug=slug
        )
        return Response(CourseDetailSerializer(course, context={"request": request}).data)
