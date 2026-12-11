# -*- coding: utf-8 -*-
"""API داشبورد — آمار با فیلتر (بخش ۱۲ و ۱۴ سند)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import api_require_perm, api_require_section
from ..constants import PERM_VIEW
from ..database import get_db
from ..models import User
from ..services.dashboard import build_dashboard

router = APIRouter(
    prefix="/api/dashboard",
    tags=["dashboard"],
    dependencies=[
        Depends(api_require_perm(PERM_VIEW)),
        # گروه‌های استانی (مسئول اجرایی/مدیر کلینیک) راه ندارند — نسخهٔ 1.14.0
        Depends(api_require_section("dashboard")),
    ],
)


@router.get("")
def dashboard(
    q: str | None = None,
    form: str | None = None,
    counselor: str | None = None,
    service_type: str | None = None,
    province_id: int | None = None,
    county_id: int | None = None,
    contact_option_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    user: User = Depends(api_require_perm(PERM_VIEW)),
    db: Session = Depends(get_db),
):
    return build_dashboard(
        db,
        user=user,
        q=q,
        form=form,
        counselor=counselor,
        service_type=service_type,
        province_id=province_id,
        county_id=county_id,
        contact_option_id=contact_option_id,
        date_from=date_from,
        date_to=date_to,
    )
