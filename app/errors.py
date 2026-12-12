"""Turn PostgreSQL errors into HTTP responses.

record_sale() and the table constraints raise errors with standard SQLSTATE
codes; psycopg maps each code to its own exception class.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg import errors

# exception class -> HTTP status
STATUS_FOR = {
    errors.NoDataFound: 404,                  # pair does not exist
    errors.ObjectNotInPrerequisiteState: 409,  # pair already sold or returned
    errors.UniqueViolation: 409,              # duplicate value
    errors.InvalidParameterValue: 422,        # sale date before purchase date
    errors.CheckViolation: 422,               # a value breaks a CHECK constraint
    errors.NotNullViolation: 422,             # a required field was sent as null
    errors.ForeignKeyViolation: 422,          # model_id or channel_id does not exist
}


def register_error_handlers(app: FastAPI) -> None:
    for exc_class, status in STATUS_FOR.items():
        app.add_exception_handler(exc_class, _handler(status))


def _handler(status: int):
    async def handle(request: Request, exc: Exception) -> JSONResponse:
        # The primary message is written by our own SQL, so it is safe to show.
        # It holds no row data beyond ids the caller already sent.
        detail = exc.diag.message_primary or "database error"
        return JSONResponse(status_code=status, content={"detail": detail})

    return handle
