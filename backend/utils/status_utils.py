from datetime import datetime, timezone
from typing import Optional, Tuple

from backend.dtos.hr_dtos.client_session_dto import ClientSessionDTO


def compute_evaluation_status(
    session: Optional[ClientSessionDTO],
    start_end: Tuple[datetime, datetime],
    now: datetime | None = None,
) -> str:

    now = now or datetime.now(timezone.utc)

    start_dt, end_dt = start_end

    if start_dt.tzinfo is None:
        start_dt = start_dt.replace(tzinfo=timezone.utc)

    if end_dt.tzinfo is None:
        end_dt = end_dt.replace(tzinfo=timezone.utc)

    # Candidate did not create a client session
    if session is None:
        return "Missed" if now > end_dt else "Pending"

    # Candidate already reviewed by HR
    review_status = session.review_status or "pending"

    if review_status in ("accepted", "rejected"):
        return "Reviewed"

    # Candidate created a session but has no login time
    login_time = session.login_time

    if not login_time:
        return "Missed" if now > end_dt else "Pending"

    if login_time.tzinfo is None:
        login_time = login_time.replace(tzinfo=timezone.utc)

    # Candidate entered during interview period
    if start_dt <= login_time <= end_dt:
        return "Pending"

    return "Missed"