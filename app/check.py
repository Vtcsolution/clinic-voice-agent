"""Check the database the server will use: connects, makes missing tables, counts rows.

    python -m app.check
"""

from sqlalchemy import func, select

from .config import settings
from .db import session
from .models import Company, Contact, User


def main() -> int:
    url = settings().database_url
    where = url.split("@")[-1] if "@" in url else url
    with session() as db:
        companies = db.scalar(select(func.count()).select_from(Company))
        contacts = db.scalar(select(func.count()).select_from(Contact))
        users = db.scalar(select(func.count()).select_from(User))
    print(f"Database OK ({where}): {companies} companies, {contacts} contacts, {users} logins.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
