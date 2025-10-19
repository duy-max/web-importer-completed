from __future__ import annotations
from typing import Callable, Dict, Any, Optional, Tuple
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import Page, Response
from corelib import logger

class ApiClient:
    def __init__(self, page: Page, base_api: Optional[str] = None, log_level: str = "INFO"):
        self.page = page
        self.base_api = (base_api or "").rstrip("/")
        self.logger = logger.Logger(prefix="API", log_level=log_level)

    # determine which response is the one the test is waiting for
    def _match_predicate(self, method: Optional[str],path_or_url: str, query: Optional[Dict[str, Any]], allow_subset: bool = True,
        base_api_override: Optional[str] = None,
    ):
        """
        Build a predicate function to match Response objects.

        Args:
            method: HTTP method to match (e.g. "GET"), or None to skip method check.
            path_or_url: full URL or path to match (if path, base API is prepended).
            query: dict of query parameters that must match (subset match).
            allow_subset: unused flag kept for compatibility.
            base_api_override: overrides the instance base_api for this predicate.

        Returns:
            A callable predicate(resp: Response) -> bool that returns True for matching responses.
        """
        base = (base_api_override or self.base_api or "").rstrip("/")
        full = path_or_url if path_or_url.startswith("http") else f"{base}{path_or_url}"

        def _norm(v: Any) -> str:
            return str(v)

        def _pred(resp: Response) -> bool:
            try:
                if method and resp.request.method.upper() != method.upper():
                    return False
                if not resp.url.startswith(full):
                    return False
                if query:
                    qs = parse_qs(urlparse(resp.url).query)
                    # so khớp subset: mọi key trong query phải khớp (lấy phần tử đầu)
                    for k, v in query.items():
                        if k not in qs:
                            return False
                        if _norm(qs[k][0]) != _norm(v):
                            return False
                return True
            except Exception:
                return False

        return _pred

    def run_and_wait_response(self, trigger: Callable[[], Any], path_or_url: str, method: Optional[str] = None, query: Optional[Dict[str, Any]] = None,
        timeout: float = 30000,
        base_api: Optional[str] = None,  # override theo call
    ) -> Tuple[Response, Any]:
        """
        Execute trigger and wait for a matching network Response.

        Args:
            trigger: callable that triggers the request (e.g. a page action).
            path_or_url: API path or full URL to wait for.
            method: optional HTTP method to match.
            query: optional dict of query params to match (subset).
            timeout: wait timeout in milliseconds.
            base_api: optional base API override for this call.

        Returns:
            (response, trigger_result) where response is the Playwright Response and
            trigger_result is the value returned by trigger().
        """
        pred = self._match_predicate(method=method, path_or_url=path_or_url, query=query, base_api_override=base_api)
        self.logger.info(f"Waiting API: {method or '*'} {path_or_url} query={query or {}} base={base_api or self.base_api}")
        with self.page.expect_response(pred, timeout=timeout) as resp_info:
            result = trigger()
        resp = resp_info.value
        self.logger.info(f"API status: {resp.status} {resp.url}")
        return resp, result

    def run_and_wait_json(self,trigger: Callable[[], Any],path_or_url: str, method: Optional[str] = None,query: Optional[Dict[str, Any]] = None, expected_status: Optional[int] = 200,
        timeout: float = 30000,
        base_api: Optional[str] = None,  # override theo call
    ) -> Tuple[Response, Any, Any]:
        """
        Execute trigger, wait for response, assert status (optional), and parse JSON.

        Args:
            trigger: callable that triggers the request.
            path_or_url: API path or full URL to wait for.
            method: optional HTTP method to match.
            query: optional dict of query params to match.
            expected_status: if not None, assert response.status == expected_status.
            timeout: wait timeout in milliseconds.
            base_api: optional base API override for this call.

        Returns:
            (response, json_data, trigger_result) where json_data is the parsed JSON or None
            if parsing failed, and trigger_result is the value returned by trigger().
        """
        resp, result = self.run_and_wait_response(
            trigger, path_or_url, method=method, query=query, timeout=timeout, base_api=base_api
        )
        if expected_status is not None:
            assert resp.status == expected_status, f"Expected {expected_status}, got {resp.status} for {resp.url}"
        try:
            data = resp.json()
        except Exception:
            data = None
        return resp, data, result