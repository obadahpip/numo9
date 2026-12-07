"""Writing import rows in bulk (T-01-T05).

``insert_rows(file, rows)`` stores a file's rows ``CHUNK`` at a time with one statement per
chunk: the chunk travels as **one JSON parameter** expanded by ``jsonb_to_recordset`` on the
server (``COPY`` is not allowed into a table with row-level security, and binding 13 parameters
per row costs more than the insert itself). A row already stored for the same ``(batch, file,
row_no)`` is left as it is (``ON CONFLICT DO NOTHING``), so writing a chunk again — a parser job
restarted half-way, T-01-T14 — never duplicates a row. Returns the number of rows inserted
(``rowcount`` counts only the rows written).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection

from .models import ImportFile, RowStatus

CHUNK = 2_000

INSERT = """
INSERT INTO xero_import_importrow
    (organisation_id, batch_id, file_id, row_no, raw, parsed, status, messages, target_id,
     created_at, updated_at)
SELECT %(org)s, %(batch)s, %(file)s, r.row_no, r.raw, r.parsed, r.status, r.messages, '',
       now(), now()
FROM jsonb_to_recordset(%(rows)s::jsonb)
     AS r(row_no integer, raw jsonb, parsed jsonb, status text, messages jsonb)
ON CONFLICT (batch_id, file_id, row_no) DO NOTHING
"""


@dataclass(frozen=True)
class NewRow:
    row_no: int
    raw: dict[str, str]
    parsed: dict[str, Any] = field(default_factory=dict)
    status: str = RowStatus.OK
    messages: list[dict[str, str]] = field(default_factory=list)

    def as_json(self) -> dict[str, Any]:
        return {
            "row_no": self.row_no,
            "raw": self.raw,
            "parsed": self.parsed,
            "status": self.status,
            "messages": self.messages,
        }


def chunks(rows: Iterable[NewRow], size: int = CHUNK) -> Iterator[list[NewRow]]:
    iterator = iter(rows)
    while chunk := list(islice(iterator, size)):
        yield chunk


def insert_chunk(file: ImportFile, chunk: list[NewRow]) -> int:
    payload = json.dumps([row.as_json() for row in chunk], cls=DjangoJSONEncoder)
    with connection.cursor() as cursor:
        cursor.execute(
            INSERT,
            {
                "org": file.organisation_id,
                "batch": file.batch_id,
                "file": file.pk,
                "rows": payload,
            },
        )
        return int(max(cursor.rowcount, 0))


def insert_rows(file: ImportFile, rows: Iterable[NewRow]) -> int:
    return sum(insert_chunk(file, chunk) for chunk in chunks(rows))
