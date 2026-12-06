"""Structured error handling: every error is {"error": {"code", "message", "details"}}."""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.ml.registry import ModelNotFoundError
from app.propagation.exceptions import InvalidInputError, OutOfRangeError, PropagationError

log = logging.getLogger("cellusense.api")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        self.status, self.code, self.message, self.details = status, code, message, details


def _resp(status: int, code: str, message: str, details=None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "details": details}})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api(_: Request, exc: ApiError):
        return _resp(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(OutOfRangeError)
    async def _oor(_: Request, exc: OutOfRangeError):
        return _resp(422, "out_of_range", str(exc))

    @app.exception_handler(InvalidInputError)
    async def _inv(_: Request, exc: InvalidInputError):
        return _resp(422, "invalid_input", str(exc))

    @app.exception_handler(PropagationError)
    async def _prop(_: Request, exc: PropagationError):
        return _resp(422, "propagation_error", str(exc))

    @app.exception_handler(ModelNotFoundError)
    async def _mnf(_: Request, exc: ModelNotFoundError):
        return _resp(409, "model_unavailable", str(exc))

    @app.exception_handler(ValueError)
    async def _val(_: Request, exc: ValueError):
        return _resp(422, "invalid_request", str(exc))

    @app.exception_handler(RequestValidationError)
    async def _req(_: Request, exc: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()]
        return _resp(422, "validation_error", "request validation failed", details)

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 409: "conflict"}.get(exc.status_code, "http_error")
        return _resp(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        log.exception("unhandled error")
        return _resp(500, "internal_error", "an unexpected error occurred")
