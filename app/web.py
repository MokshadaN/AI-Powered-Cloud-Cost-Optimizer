import argparse
from collections.abc import Sequence
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from pydantic import ValidationError

from app.cli import AppPaths, format_report
from app.llm.client import LLMClient
from app.services.billing_generator import (
    SUPPORTED_BILLING_PROVIDERS,
    BillingGenerationError,
    generate_mock_billing,
)
from app.services.profile_extractor import (
    ProfileExtractionError,
    extract_project_profile,
    save_project_description,
)
from app.services.recommendation_engine import (
    RecommendationError,
    generate_cost_optimization_report,
)
from app.utils.file_handler import read_json_file, read_text_file
from app.utils.html_report import render_report_html
from app.validators.schemas import (
    BillingRecord,
    CostOptimizationReport,
    ProjectProfile,
)

WEB_UI_PATH = Path(__file__).resolve().parent / "web_ui.html"


def _load_optional_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        return read_json_file(path)
    except ValueError:
        return None


def load_current_state(paths: AppPaths) -> dict[str, Any]:
    description: str | None = None
    if paths.description.is_file():
        try:
            description = read_text_file(paths.description, allow_empty=True).strip()
        except OSError:
            description = None

    profile_data = _load_optional_json(paths.profile)
    if profile_data is not None:
        try:
            profile_data = ProjectProfile.model_validate(profile_data).model_dump()
        except ValidationError:
            profile_data = None

    billing_data = _load_optional_json(paths.billing)
    if isinstance(billing_data, list):
        try:
            billing_data = [
                BillingRecord.model_validate(item).model_dump() for item in billing_data
            ]
        except ValidationError:
            billing_data = None
    else:
        billing_data = None

    report_data = _load_optional_json(paths.report)
    if report_data is not None:
        try:
            report_data = CostOptimizationReport.model_validate(report_data).model_dump()
        except ValidationError:
            report_data = None

    return {
        "description": description,
        "profile": profile_data,
        "billing": billing_data,
        "report": report_data,
    }


def run_analysis_payload(
    description: str,
    cloud_provider: str,
    paths: AppPaths,
    client: LLMClient | None = None,
) -> dict[str, Any]:
    save_project_description(description, paths.description)
    profile = extract_project_profile(paths.description, paths.profile, client=client)
    records = generate_mock_billing(
        paths.profile,
        paths.billing,
        client=client,
        cloud_provider=cloud_provider,
    )
    report = generate_cost_optimization_report(
        paths.profile,
        paths.billing,
        paths.report,
        client=client,
    )
    return {
        "description": description.strip(),
        "profile": profile.model_dump(),
        "billing": [record.model_dump() for record in records],
        "report": report.model_dump(),
    }


def _json_response(
    status: HTTPStatus, payload: Any
) -> tuple[HTTPStatus, bytes, str, dict[str, str]]:
    encoded = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
    return status, encoded, "application/json; charset=utf-8", {}


def _parse_json_object(body: bytes) -> tuple[dict[str, Any] | None, tuple[HTTPStatus, bytes, str, dict[str, str]] | None]:
    if not body.strip():
        return {}, None
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, _json_response(
            HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."}
        )
    if not isinstance(payload, dict):
        return None, _json_response(
            HTTPStatus.BAD_REQUEST,
            {"error": "Request body must be a JSON object."},
        )
    return payload, None


def _validate_provider(raw_provider: Any) -> tuple[str | None, tuple[HTTPStatus, bytes, str, dict[str, str]] | None]:
    cloud_provider = str(raw_provider or "cloud-agnostic").strip().lower()
    if cloud_provider not in SUPPORTED_BILLING_PROVIDERS:
        supported = ", ".join(SUPPORTED_BILLING_PROVIDERS)
        return None, _json_response(
            HTTPStatus.BAD_REQUEST,
            {
                "error": f"Unsupported cloud provider '{cloud_provider}'. Choose from: {supported}."
            },
        )
    return cloud_provider, None


def dispatch_request(
    method: str,
    target: str,
    body: bytes = b"",
    *,
    paths: AppPaths | None = None,
    client: LLMClient | None = None,
) -> tuple[HTTPStatus, bytes, str, dict[str, str]]:
    active_paths = paths or AppPaths()
    parsed = urlparse(target)

    if method == "GET":
        if parsed.path == "/":
            return (
                HTTPStatus.OK,
                WEB_UI_PATH.read_bytes(),
                "text/html; charset=utf-8",
                {},
            )

        if parsed.path == "/api/state":
            return _json_response(HTTPStatus.OK, load_current_state(active_paths))

        if parsed.path == "/api/export":
            query = parse_qs(parsed.query)
            fmt = (query.get("format", ["json"])[0] or "json").strip().lower()
            if fmt not in {"json", "txt", "html"}:
                return _json_response(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"Unsupported export format '{fmt}'."},
                )

            try:
                report = CostOptimizationReport.model_validate(
                    read_json_file(active_paths.report)
                )
            except FileNotFoundError:
                return _json_response(
                    HTTPStatus.NOT_FOUND,
                    {"error": "No report generated yet. Run analysis first."},
                )
            except (ValueError, ValidationError) as exc:
                return _json_response(
                    HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}
                )

            if fmt == "txt":
                content = (format_report(report) + "\n").encode("utf-8")
                ctype = "text/plain; charset=utf-8"
                filename = "cost_optimization_report.txt"
            elif fmt == "html":
                content = render_report_html(report).encode("utf-8")
                ctype = "text/html; charset=utf-8"
                filename = "cost_optimization_report.html"
            else:
                content = (
                    json.dumps(report.model_dump(), indent=2, ensure_ascii=False)
                    + "\n"
                ).encode("utf-8")
                ctype = "application/json; charset=utf-8"
                filename = "cost_optimization_report.json"

            return (
                HTTPStatus.OK,
                content,
                ctype,
                {"Content-Disposition": f'attachment; filename="{filename}"'},
            )

        return _json_response(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    if method == "POST":
        post_routes = {
            "/api/analyze",
            "/api/steps/profile",
            "/api/steps/billing",
            "/api/steps/report",
        }
        if parsed.path not in post_routes:
            return _json_response(
                HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."}
            )

        payload, error_response = _parse_json_object(body)
        if error_response is not None:
            return error_response
        assert payload is not None

        if parsed.path == "/api/steps/profile":
            description = str(payload.get("description", ""))
            if not description.strip():
                return _json_response(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Project description cannot be empty."},
                )
            try:
                save_project_description(description, active_paths.description)
                profile = extract_project_profile(
                    active_paths.description,
                    active_paths.profile,
                    client=client,
                )
            except ProfileExtractionError as exc:
                return _json_response(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return _json_response(
                HTTPStatus.OK,
                {"description": description.strip(), "profile": profile.model_dump()},
            )

        if parsed.path == "/api/steps/billing":
            cloud_provider, provider_error = _validate_provider(
                payload.get("cloud_provider", "cloud-agnostic")
            )
            if provider_error is not None:
                return provider_error
            assert cloud_provider is not None
            try:
                records = generate_mock_billing(
                    active_paths.profile,
                    active_paths.billing,
                    client=client,
                    cloud_provider=cloud_provider,
                )
            except BillingGenerationError as exc:
                return _json_response(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return _json_response(
                HTTPStatus.OK,
                {"billing": [record.model_dump() for record in records]},
            )

        if parsed.path == "/api/steps/report":
            try:
                report = generate_cost_optimization_report(
                    active_paths.profile,
                    active_paths.billing,
                    active_paths.report,
                    client=client,
                )
            except RecommendationError as exc:
                return _json_response(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return _json_response(HTTPStatus.OK, {"report": report.model_dump()})

        description = str(payload.get("description", ""))
        if not description.strip():
            return _json_response(
                HTTPStatus.BAD_REQUEST,
                {"error": "Project description cannot be empty."},
            )

        cloud_provider, provider_error = _validate_provider(
            payload.get("cloud_provider", "cloud-agnostic")
        )
        if provider_error is not None:
            return provider_error
        assert cloud_provider is not None

        try:
            result = run_analysis_payload(
                description,
                cloud_provider,
                active_paths,
                client=client,
            )
        except (
            ProfileExtractionError,
            BillingGenerationError,
            RecommendationError,
        ) as exc:
            return _json_response(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})

        return _json_response(HTTPStatus.OK, result)

    return _json_response(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "Method not allowed."})


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    paths: AppPaths | None = None,
    client: LLMClient | None = None,
    quiet: bool = False,
) -> ThreadingHTTPServer:
    active_paths = paths or AppPaths()

    class RequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            if not quiet:
                super().log_message(format, *args)

        def _write_dispatched(
            self,
            status: HTTPStatus,
            body: bytes,
            content_type: str,
            headers: dict[str, str],
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            status, body, content_type, headers = dispatch_request(
                "GET", self.path, paths=active_paths, client=client
            )
            self._write_dispatched(status, body, content_type, headers)

        def do_POST(self) -> None:
            length_header = self.headers.get("Content-Length", "0")
            try:
                length = int(length_header)
            except ValueError:
                status, body, content_type, headers = _json_response(
                    HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."}
                )
                self._write_dispatched(status, body, content_type, headers)
                return

            raw_body = self.rfile.read(length)
            status, body, content_type, headers = dispatch_request(
                "POST", self.path, raw_body, paths=active_paths, client=client
            )
            self._write_dispatched(status, body, content_type, headers)

    return ThreadingHTTPServer((host, port), RequestHandler)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the AI Cloud Cost Optimizer web frontend."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host address.")
    parser.add_argument("--port", type=int, default=8000, help="Bind port number.")
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    server = create_server(args.host, args.port)
    bound_host, bound_port = server.server_address[:2]
    print(f"AI Cloud Cost Optimizer web UI running at http://{bound_host}:{bound_port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down web UI.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
