"""Pipeline-oriented CLI for the RZMS API."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TextIO

from pydantic import ValidationError as PydanticValidationError

from iana_rzms_sdk import __version__
from iana_rzms_sdk._client import RzmsClient
from iana_rzms_sdk._logging import LOGGER_NAME, SanitizeLogFilter, logger
from iana_rzms_sdk.errors import (
    ApiError,
    AuthenticationError,
    ConfigurationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    RzmsError,
    ServerError,
    TransportError,
    UpgradeRequiredError,
    ValidationError,
)
from iana_rzms_sdk.models import (
    ChangeRequestField,
    ChangeRequestStatus,
    DomainUpdate,
    Environment,
)

MAX_UPDATE_FILE_BYTES = 1_000_000

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_AUTH = 2
EXIT_CLIENT = 3
EXIT_TRANSIENT = 4
EXIT_INTERNAL = 5

_LOG_LEVELS = {
    "critical": logging.CRITICAL,
    "crit": logging.CRITICAL,
    "error": logging.ERROR,
    "warning": logging.WARNING,
    "warn": logging.WARNING,
    "info": logging.INFO,
    "debug": logging.DEBUG,
}


def _configure_logging(level_name: str, stream: TextIO = sys.stderr) -> None:
    level = _LOG_LEVELS.get(level_name.lower(), logging.INFO)
    root = logging.getLogger(LOGGER_NAME)
    root.handlers.clear()
    root.setLevel(level)
    root.propagate = False
    handler = logging.StreamHandler(stream)
    handler.addFilter(SanitizeLogFilter())
    handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    root.addHandler(handler)
    if level == logging.DEBUG:
        root.warning(
            "DEBUG logging enabled: full request/response bodies are logged, "
            "which may include contact names, emails and addresses. "
            "Tokens are redacted. Do not share DEBUG logs unredacted."
        )


def _emit_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


def _model_json(model: Any) -> Any:
    if hasattr(model, "model_dump"):
        return model.model_dump(by_alias=True, exclude_none=True, mode="json")
    if isinstance(model, list):
        return [_model_json(item) for item in model]
    return model


def _resolve_environment(args: argparse.Namespace) -> Environment | str:
    if args.base_url:
        return str(args.base_url)
    env = args.environment or os.environ.get("RZMS_ENVIRONMENT")
    if not env:
        msg = (
            "environment is required: pass --environment ote|production, "
            "set RZMS_ENVIRONMENT, or pass --base-url"
        )
        raise ConfigurationError(msg)
    env_normalized = str(env).strip().lower()
    if env_normalized in {"ote", "production"}:
        return Environment(env_normalized)
    return str(env)


def _resolve_token(args: argparse.Namespace) -> str:
    token = args.token or os.environ.get("RZMS_TOKEN")
    if not token:
        msg = "token is required: pass --token or set RZMS_TOKEN"
        raise ConfigurationError(msg)
    return str(token)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rzms",
        description=(
            "Pipeline-friendly CLI for the IANA Root Zone Management System (RZMS) API. "
            "Success payloads are written as JSON to stdout; logs go to stderr."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--environment",
        choices=["ote", "production"],
        help="RZMS environment (or set RZMS_ENVIRONMENT). Required unless --base-url is set.",
    )
    parser.add_argument(
        "--base-url",
        help="Custom API base URL ending in /v1 (overrides --environment).",
    )
    parser.add_argument(
        "--token",
        help=(
            "API bearer token (discouraged: visible in process lists/history; prefer RZMS_TOKEN)."
        ),
    )
    parser.add_argument(
        "--log-level",
        default=os.environ.get("RZMS_LOG_LEVEL", "info"),
        choices=sorted({*_LOG_LEVELS}),
        help="Log level for stderr (default: info, or RZMS_LOG_LEVEL).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="HTTP timeout in seconds (default: 60).",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    domains = subparsers.add_parser("domains", help="Domain operations")
    domains_sub = domains.add_subparsers(dest="domains_command", required=True)
    domains_sub.add_parser("list", help="List managed domains")
    get_domain = domains_sub.add_parser("get", help="Get a domain")
    get_domain.add_argument("name", help="Domain name (A-label)")
    update_domain = domains_sub.add_parser(
        "update",
        help="Preview (default) or submit a domain update from a JSON file",
    )
    update_domain.add_argument("name", help="Domain name (A-label)")
    update_domain.add_argument(
        "--file",
        "-f",
        required=True,
        type=Path,
        help="JSON file with a DomainUpdate payload (camelCase or snake_case)",
    )
    update_domain.add_argument(
        "--submit",
        action="store_true",
        help="Submit the update. Without this flag, runs update-dry-run only.",
    )

    requests_parser = subparsers.add_parser("requests", help="Change request operations")
    requests_sub = requests_parser.add_subparsers(dest="requests_command", required=True)
    list_requests = requests_sub.add_parser("list", help="List change requests")
    list_requests.add_argument(
        "--status",
        required=True,
        choices=[s.value for s in ChangeRequestStatus],
        help="Change request status filter",
    )
    list_requests.add_argument(
        "--fields",
        nargs="+",
        choices=[f.value for f in ChangeRequestField],
        help="Optional fields to include",
    )
    get_request = requests_sub.add_parser("get", help="Get a change request")
    get_request.add_argument("id", help="Change request id (e.g. RAA1234567)")

    for action in ("approve", "reject", "withdraw"):
        action_parser = requests_sub.add_parser(
            action, help=f"{action.capitalize()} a change request"
        )
        action_parser.add_argument("id", help="Change request id")
        action_parser.add_argument("--comment", default=None, help="Optional comment")
        action_parser.add_argument(
            "--submit",
            action="store_true",
            help=f"Actually {action} the request. Without this flag the command refuses to mutate.",
        )

    return parser


def _load_domain_update(path: Path) -> DomainUpdate:
    try:
        if path.stat().st_size > MAX_UPDATE_FILE_BYTES:
            msg = f"Update file {path} exceeds {MAX_UPDATE_FILE_BYTES} bytes; refusing to read"
            raise ConfigurationError(msg)
        raw = path.read_text(encoding="utf-8")
    except ConfigurationError:
        raise
    except OSError as exc:
        msg = f"Failed to read update file {path}: {exc}"
        raise ConfigurationError(msg) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        msg = f"Invalid JSON in {path}: {exc}"
        raise ConfigurationError(msg) from exc
    try:
        return DomainUpdate.model_validate(data)
    except PydanticValidationError as exc:
        msg = f"Invalid DomainUpdate in {path}: {exc}"
        raise ConfigurationError(msg) from exc


def _run_command(args: argparse.Namespace) -> int:
    if args.token:
        logger.warning(
            "Using --token: the credential may be visible in process lists "
            "and shell history. Prefer RZMS_TOKEN."
        )
    token = _resolve_token(args)
    environment = _resolve_environment(args)

    with RzmsClient(token=token, environment=environment, timeout=args.timeout) as client:
        if args.command == "domains":
            return _run_domains(client, args)
        if args.command == "requests":
            return _run_requests(client, args)
        msg = f"Unknown command: {args.command}"
        raise ConfigurationError(msg)


def _run_domains(client: RzmsClient, args: argparse.Namespace) -> int:
    if args.domains_command == "list":
        domains = client.list_domains()
        _emit_json({"domains": domains})
        return EXIT_OK
    if args.domains_command == "get":
        domain = client.get_domain(args.name)
        _emit_json(_model_json(domain))
        return EXIT_OK
    if args.domains_command == "update":
        update = _load_domain_update(args.file)
        if args.submit:
            created = client.update_domain(args.name, update)
            _emit_json({"changeRequests": _model_json(created)})
        else:
            preview = client.preview_domain_update(args.name, update)
            _emit_json(_model_json(preview))
        return EXIT_OK
    msg = f"Unknown domains command: {args.domains_command}"
    raise ConfigurationError(msg)


def _run_requests(client: RzmsClient, args: argparse.Namespace) -> int:
    if args.requests_command == "list":
        fields = args.fields
        requests = client.list_change_requests(args.status, fields=fields)
        _emit_json({"requests": _model_json(requests)})
        return EXIT_OK
    if args.requests_command == "get":
        request = client.get_change_request(args.id)
        _emit_json(_model_json(request))
        return EXIT_OK
    if args.requests_command in {"approve", "reject", "withdraw"}:
        if not args.submit:
            msg = f"requests {args.requests_command} mutates state; re-run with --submit to confirm"
            raise ConfigurationError(msg)
        comment = args.comment
        if args.requests_command == "approve":
            client.approve_change_request(args.id, comment=comment)
        elif args.requests_command == "reject":
            client.reject_change_request(args.id, comment=comment)
        else:
            client.withdraw_change_request(args.id, comment=comment)
        _emit_json({"id": args.id, "action": args.requests_command, "status": "ok"})
        return EXIT_OK
    msg = f"Unknown requests command: {args.requests_command}"
    raise ConfigurationError(msg)


def exit_code_for_error(exc: BaseException) -> int:
    if isinstance(exc, ConfigurationError):
        return EXIT_USAGE
    if isinstance(exc, (AuthenticationError, ForbiddenError, UpgradeRequiredError)):
        return EXIT_AUTH
    if isinstance(exc, (NotFoundError, ConflictError, ValidationError)):
        return EXIT_CLIENT
    if isinstance(exc, (RateLimitError, ServerError, TransportError)):
        return EXIT_TRANSIENT
    if isinstance(exc, ApiError):
        if exc.status_code in {401, 403, 426}:
            return EXIT_AUTH
        if exc.status_code in {404, 409, 422, 400}:
            return EXIT_CLIENT
        if exc.status_code == 429 or exc.status_code >= 500:
            return EXIT_TRANSIENT
        return EXIT_CLIENT
    if isinstance(exc, RzmsError):
        return EXIT_CLIENT
    return EXIT_INTERNAL


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return EXIT_OK
        if isinstance(code, int):
            return code if code in {EXIT_OK, EXIT_USAGE} else EXIT_USAGE
        return EXIT_USAGE

    _configure_logging(args.log_level)
    try:
        return _run_command(args)
    except ConfigurationError as exc:
        logger.critical("%s", exc)
        return EXIT_USAGE
    except (AuthenticationError, ForbiddenError, UpgradeRequiredError) as exc:
        logger.critical("%s", exc)
        return EXIT_AUTH
    except RzmsError as exc:
        code = exit_code_for_error(exc)
        if code == EXIT_AUTH:
            logger.critical("%s", exc)
        elif code == EXIT_TRANSIENT:
            logger.warning("%s", exc)
        else:
            logger.warning("%s", exc)
        return code
    except Exception as exc:
        logger.critical("Unexpected error: %s", exc)
        return EXIT_INTERNAL


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
