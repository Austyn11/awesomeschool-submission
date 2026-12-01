"""모집 마감일을 필수로 바꾼다.

연락 가능 날짜의 범위가 마감일에 기댄다(docs/spec.md 5절). 마감일이 비어 있던 교육에는
이 마이그레이션을 적용하는 날로부터 120일 뒤를 넣는다.
"""

from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone

FILL_DAYS = 120


def fill_missing_deadlines(apps, schema_editor):
    Course = apps.get_model("courses", "Course")
    deadline = timezone.localdate() + timedelta(days=FILL_DAYS)
    Course.objects.filter(application_deadline__isnull=True).update(application_deadline=deadline)


class Migration(migrations.Migration):
    dependencies = [
        ("courses", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(fill_missing_deadlines, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="course",
            name="application_deadline",
            field=models.DateField(verbose_name="모집 마감일"),
        ),
    ]
