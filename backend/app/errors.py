from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.detection.registry import DetectionUnavailable
from app.schemas import ErrorDetail, ErrorResponse


def error_response(status: int, code: str, message: str, headers=None) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def register_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return error_response(error.status_code, "http_error", str(error.detail), error.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        return error_response(422, "invalid_request", "Request validation failed.")

    @app.exception_handler(DetectionUnavailable)
    async def detection_error(request: Request, error: DetectionUnavailable):
        return error_response(503, "detection_unavailable", "Detection unavailable. Retry this event.")

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, error: SQLAlchemyError):
        return error_response(503, "database_unavailable", "Database check failed.")

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        return error_response(500, "internal_error", "Unexpected server error.")
