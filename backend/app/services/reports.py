from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, date, datetime

from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError
from app.core.permissions import Principal
from app.models.organization import Branch, Counter, Service
from app.models.queue import Ticket


REPORT_HEADERS = [
    "Mã vé",
    "Chi nhánh",
    "Dịch vụ",
    "Quầy",
    "Trạng thái",
    "Ngày nghiệp vụ",
    "Thời điểm cấp",
    "Thời điểm gọi",
    "Bắt đầu phục vụ",
    "Hoàn thành",
]


def _report_cell(value, *, xlsx: bool):
    if hasattr(value, "value"):
        value = value.value
    if isinstance(value, datetime):
        if xlsx:
            return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
        return value.isoformat()
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


class ReportService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _rows(
        self,
        principal: Principal,
        organization_id: uuid.UUID | None,
        start_date: date,
        end_date: date,
        branch_id: uuid.UUID | None,
    ) -> list[tuple]:
        if organization_id is None:
            if not principal.is_super_admin:
                raise ForbiddenError(
                    "ORGANIZATION_ACCESS_DENIED", "Cần chọn phạm vi tổ chức"
                )
        else:
            principal.require_organization(organization_id)
        filters = [Ticket.business_date >= start_date, Ticket.business_date <= end_date]
        if organization_id is not None:
            filters.append(Ticket.organization_id == organization_id)
        if branch_id:
            principal.require_branch(branch_id)
            filters.append(Ticket.branch_id == branch_id)
        return list(
            (
                await self.session.execute(
                    select(
                        Ticket.display_number,
                        Branch.name,
                        Service.name,
                        Counter.name,
                        Ticket.status,
                        Ticket.business_date,
                        Ticket.issued_at,
                        Ticket.called_at,
                        Ticket.service_started_at,
                        Ticket.completed_at,
                    )
                    .join(Branch, Branch.id == Ticket.branch_id)
                    .join(Service, Service.id == Ticket.service_id)
                    .outerjoin(Counter, Counter.id == Ticket.counter_id)
                    .where(*filters)
                    .order_by(Ticket.issued_at)
                )
            ).all()
        )

    async def csv_bytes(
        self,
        principal: Principal,
        organization_id: uuid.UUID | None,
        start_date: date,
        end_date: date,
        branch_id: uuid.UUID | None,
    ) -> bytes:
        rows = await self._rows(principal, organization_id, start_date, end_date, branch_id)
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(REPORT_HEADERS)
        for row in rows:
            writer.writerow([_report_cell(value, xlsx=False) for value in row])
        return ("\ufeff" + stream.getvalue()).encode("utf-8")

    async def xlsx_bytes(
        self,
        principal: Principal,
        organization_id: uuid.UUID | None,
        start_date: date,
        end_date: date,
        branch_id: uuid.UUID | None,
    ) -> bytes:
        rows = await self._rows(principal, organization_id, start_date, end_date, branch_id)
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("Báo cáo hàng chờ")
        sheet.append(REPORT_HEADERS)
        for row in rows:
            sheet.append([_report_cell(value, xlsx=True) for value in row])
        output = io.BytesIO()
        workbook.save(output)
        return output.getvalue()

