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
        help_text="오늘(한국 시간) 신청을 받는지. 마감일 당일까지 받는다"
    )

    class Meta:
        model = Course
        fields = ["slug", "title", "summary", "image", "application_deadline", "is_open"]
        read_only_fields = fields

    def get_is_open(self, course: Course) -> bool:
        return course.is_open_on(timezone.localdate())


class CourseDetailSerializer(CourseListSerializer):
    curriculum = CurriculumItemSerializer(source="curriculum_items", many=True, read_only=True)

    class Meta(CourseListSerializer.Meta):
        fields = [*CourseListSerializer.Meta.fields, "description", "curriculum"]
        read_only_fields = fields


class PublicErrorSerializer(serializers.Serializer):
    """400이 아닌 오류의 본문(docs/spec.md 7절). API 문서에 쓴다."""

    code = serializers.CharField(help_text="오류 코드. 예: not_found, forbidden, throttled")
    message = serializers.CharField(help_text="사람이 읽는 문구")
