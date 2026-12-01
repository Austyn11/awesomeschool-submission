"""교육 조회 API(공개). 공개 API는 뷰가 AllowAny를 명시한다.

공개된 교육만 보인다. 공개되지 않은 교육은 없는 교육과 같은 404다(docs/spec.md 4절).
"""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.serializers import ErrorSerializer

from .models import COURSES_PER_PAGE, Course
from .serializers import CourseDetailSerializer, CourseListSerializer, CoursePageSerializer


class CourseListPagination(PageNumberPagination):
    """한 페이지 여섯 개. 페이지 크기를 바꾸는 파라미터는 받지 않는다. 없는 페이지는 404다."""

    page_size = COURSES_PER_PAGE
    # DRF의 기본값은 page=last를 마지막 페이지로 답한다. 숫자가 아닌 값은 모두 404로 둔다.
    last_page_strings = ()


class CourseListAPIView(APIView):
    """GET 공개된 교육 목록"""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="courses_list",
        summary="공개된 교육 목록",
        description="공개된 교육을 등록한 순서로, 한 페이지에 여섯 개씩 돌려준다.",
        parameters=[OpenApiParameter("page", int, description="페이지 번호. 1부터")],
        responses={200: CoursePageSerializer, 404: ErrorSerializer},
    )
    def get(self, request):
        paginator = CourseListPagination()
        courses = Course.objects.published().in_list_order(timezone.localdate())
        page = paginator.paginate_queryset(courses, request, view=self)
        serializer = CourseListSerializer(page, many=True, context={"request": request})
        return paginator.get_paginated_response(serializer.data)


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
