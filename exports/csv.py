"""CSV 내려받기의 출력 형식(docs/spec.md 10절 "CSV 내려받기").

행을 메모리에 모으지 않고 한 줄씩 낸다. 열과 값은 services.export_rows가 정한다.
"""

import csv
from collections.abc import Iterator

from django.db.models import QuerySet

from applications.models import Application

from .services import COLUMNS, export_rows

# Excel이 UTF-8로 읽게 하는 표시. 없으면 한글이 깨진다.
BOM = "﻿"


class _Echo:
    """csv.writer가 쓴 한 줄을 모으지 않고 그대로 돌려준다."""

    def write(self, value: str) -> str:
        return value


def stream_csv(queryset: QuerySet[Application]) -> Iterator[str]:
    """BOM과 머리 행, 이어서 신청마다 한 줄. 쿼리셋은 조금씩 읽는다."""
    writer = csv.writer(_Echo())
    yield BOM + writer.writerow(COLUMNS)
    for row in export_rows(queryset.iterator(chunk_size=500)):
        yield writer.writerow(row)
