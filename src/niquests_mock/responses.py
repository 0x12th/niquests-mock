from datetime import timedelta
from email.message import Message
from email.utils import formatdate
from http import HTTPStatus
from http.cookies import SimpleCookie
from io import BytesIO
from typing import Any, cast

import orjson
from niquests.cookies import RequestsCookieJar, cookiejar_from_dict, extract_cookies_to_jar
from niquests.models import AsyncResponse, PreparedRequest, Response
from niquests.packages import urllib3
from niquests.structures import CaseInsensitiveDict
from niquests.utils import get_encoding_from_headers

from niquests_mock.models import UNSET, UnsetType


def _response_bytes(
    *,
    content: bytes | str | None,
    text: str | None,
    json: Any | UnsetType,
) -> tuple[bytes | None, str | None]:
    if json is not UNSET:
        return orjson.dumps(json), "application/json"
    if text is not None:
        return text.encode("utf-8"), "text/plain; charset=utf-8"
    if isinstance(content, str):
        return content.encode("utf-8"), None
    return content, None


def _reason_phrase(status_code: int, reason: str | None) -> str:
    if reason is not None:
        return reason
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return str(status_code)


class _ResponseBody(BytesIO):
    def __init__(self, body: bytes, message: Message) -> None:
        super().__init__(body)
        self.msg = message

    def isclosed(self) -> bool:
        return self.closed


def ensure_raw(response: Response) -> None:
    """Supply the raw transport metadata used by Session cookies and redirects."""
    if response.raw is not None:
        return
    message = Message()
    for name, value in response.headers.items():
        message[name] = value
    body = _ResponseBody(response.content or b"", message)
    response.raw = urllib3.HTTPResponse(
        body=body,
        preload_content=False,
        original_response=cast("Any", body),
    )
    # Parse header cookies before adding jar cookies to transport metadata.
    # Re-extracting synthesized cookies into the response jar would duplicate
    # domainless cookies under the request host and break name-based lookup.
    extract_cookies_to_jar(response.cookies, response.request, response.raw)
    for cookie in response.cookies:
        encoded: SimpleCookie = SimpleCookie()
        encoded[cookie.name] = cookie.value or ""
        encoded[cookie.name]["path"] = cookie.path or "/"
        if cookie.domain_specified:
            encoded[cookie.name]["domain"] = cookie.domain
        if cookie.secure:
            encoded[cookie.name]["secure"] = True
        if cookie.expires is not None:
            encoded[cookie.name]["expires"] = formatdate(cookie.expires, usegmt=True)
        if cookie.has_nonstandard_attr("HttpOnly"):
            encoded[cookie.name]["httponly"] = True
        if cookie.has_nonstandard_attr("SameSite"):
            encoded[cookie.name]["samesite"] = cookie.get_nonstandard_attr("SameSite")
        if cookie.comment:
            encoded[cookie.name]["comment"] = cookie.comment
        if cookie.version:
            encoded[cookie.name]["version"] = str(cookie.version)
        message["Set-Cookie"] = encoded[cookie.name].OutputString()


def as_async_response(response: Response) -> AsyncResponse:
    if isinstance(response, AsyncResponse):
        return response
    ensure_raw(response)
    original = getattr(response.raw, "_original_response", None)
    body = _ResponseBody(response.content or b"", getattr(original, "msg", Message()))
    raw = urllib3.AsyncHTTPResponse(
        body=body,
        preload_content=False,
        original_response=cast("Any", body),
    )
    # AsyncResponse.iter_content reads raw even when content is cached. Keep
    # genuine, initially unconsumed async raw data for both iteration and reads.
    response.raw = raw
    response._content = False
    response._content_consumed = False
    response.__class__ = AsyncResponse
    # The runtime class changed; discard the earlier isinstance narrowing.
    return cast("AsyncResponse", cast("object", response))


def build_response(
    request: PreparedRequest,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
    content: bytes | str | None = None,
    text: str | None = None,
    json: Any | UnsetType = UNSET,
    cookies: dict[str, str] | None = None,
    reason: str | None = None,
) -> Response:
    response = Response()
    response.request = request
    response.url = request.url
    response.status_code = status_code
    response.headers = CaseInsensitiveDict(headers or {})
    response.encoding = get_encoding_from_headers(response.headers)
    response.reason = _reason_phrase(status_code, reason)
    response.elapsed = timedelta(0)

    body, default_content_type = _response_bytes(content=content, text=text, json=json)
    if default_content_type:
        response.headers.setdefault("Content-Type", default_content_type)
        response.encoding = "utf-8"

    response._content = body or b""
    response._content_consumed = True
    if cookies:
        response.cookies = cast("RequestsCookieJar", cookiejar_from_dict(cookies))
    if body is not None:
        response.headers.setdefault("Content-Length", str(len(body)))
    ensure_raw(response)
    return response


__all__ = ["build_response"]
