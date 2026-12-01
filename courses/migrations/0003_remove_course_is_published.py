"""공개 여부를 지운다.

교육을 등록하거나 고치는 화면이 없어 켜고 끌 방법이 없는 값이었다. 등록된 교육은 모두
포털에 보인다(docs/spec.md 4절).
"""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("courses", "0002_course_deadline_required"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="course",
            name="is_published",
        ),
    ]
