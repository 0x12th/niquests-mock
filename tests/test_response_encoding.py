import asyncio

import niquests
import pytest

from niquests_mock import MockRouter


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    ("content_type", "content", "expected", "encoding"),
    [
        ("text/plain; charset=utf-16-le", b"A\x00", "A", "utf-16-le"),
        ("text/plain; charset=iso-8859-1", b"\xc0", "\u00c0", "iso-8859-1"),
        ("application/json; charset=utf-16-le", b"{\x00}\x00", "{}", "utf-16-le"),
        ("application/json", b"{}", "{}", "utf-8"),
    ],
)
def test_response_uses_header_encoding(asynchronous, content_type, content, expected, encoding):
    async def get_async():
        async with niquests.AsyncSession() as session:
            return await session.get("https://example.test/")

    with MockRouter() as router:
        router.get("https://example.test/").respond(
            content=content, headers={"Content-Type": content_type}
        )
        response = (
            asyncio.run(get_async()) if asynchronous else niquests.get("https://example.test/")
        )

    assert response.text == expected
    assert response.encoding == encoding
