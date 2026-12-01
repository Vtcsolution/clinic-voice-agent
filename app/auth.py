"""Who may open the clinic's dashboard: user "clinic" with the password from .env."""

import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from .config import settings

basic = HTTPBasic(realm="Clinic dashboard")


def staff(creds: HTTPBasicCredentials = Depends(basic)) -> None:
    password = settings().dashboard_password
    ok = bool(password) and creds.username == "clinic" and secrets.compare_digest(creds.password.encode(), password.encode())
    if not ok:
        raise HTTPException(status_code=401, detail="Wrong password", headers={"WWW-Authenticate": 'Basic realm="Clinic dashboard"'})
