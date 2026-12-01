"""교육 조회 API의 시리얼라이저. 읽기 전용이다.

번호(id)와 공개 여부는 내보내지 않는다. 공개 API다.
"""

from django.utils import timezone
from rest_framework import serializers

from .models import Course, CurriculumItem


class CurriculumItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CurriculumItem
        fields = ["order", "title", "description"]
        read_only_fields = fields


class CourseListSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(
        read_only=True, allow_null=True, help_text="대표 이미지의 주소. 없으면 null"
    )
    is_open = serializers.SerializerMethodField(
        help_text=(
            "오늘(한국 시간) 신청을 받는지. 고를 수 있는 연락 가능 날짜가 남은 날까지 받는다. "
            "모집 마감일보다 먼저 닫힌다"
        )
    )
    last_contact_date = serializers.DateField(
        read_only=True, help_text="고를 수 있는 가장 늦은 연락 가능 날짜. 모집 마감일의 7일 전이다"
    )

    class Meta:
        model = Course
        fields = [
            "slug",
            "title",
            "summary",
            "image",
            "application_deadline",
            "last_contact_date",
            "is_open",
        ]
        read_only_fields = fields

    def get_is_open(self, course: Course) -> bool:
        return course.is_open_on(timezone.localdate())


class CoursePageSerializer(serializers.Serializer):
    """목록의 응답. DRF의 PageNumberPagination이 내는 모양이다. 문서에 적는 데 쓴다."""

    count = serializers.IntegerField(help_text="공개된 교육의 전체 수")
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = CourseListSerializer(many=True)


class CourseDetailSerializer(CourseListSerializer):
    curriculum = CurriculumItemSerializer(source="curriculum_items", many=True, read_only=True)

    class Meta(CourseListSerializer.Meta):
        fields = [*CourseListSerializer.Meta.fields, "description", "curriculum"]
        read_only_fields = fields
