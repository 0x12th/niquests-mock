import asyncio
import re

import niquests
import pytest

import niquests_mock as nmock
from niquests_mock import MockRouter


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example.test/café",
        "https://api.example.test/hello world",
        "https://api.example.test/search?q=café au lait",
        "https://münich.example.test/",
        "HTTPS://API.EXAMPLE.TEST/users",
        "https://api.example.test",
        "https://api.example.test/%7euser",
    ],
)
@pytest.mark.parametrize("exact", [True, False])
def test_literal_url_matches_niquests_preparation(url, exact):
    with MockRouter() as router:
        route = router.route(url, method="GET" if exact else None).respond(text="matched")
        response = niquests.get(url)

    assert response.text == "matched"
    route.assert_called_once_with(url=url)


def test_relative_unicode_url_is_normalized_after_base_resolution():
    pattern = nmock.M(url="/café au lait")
    with MockRouter(base_url="https://münich.example.test/api") as router:
        route = router.get(pattern).respond(text="matched")
        response = niquests.get("https://münich.example.test/api/café au lait")

    assert response.text == "matched"
    route.assert_called_once_with(url=pattern)


def test_literal_url_with_params_normalizes_path():
    with MockRouter() as router:
        route = router.get(
            "https://api.example.test/café au lait?ignored=true", params={"page": 2}
        ).respond(text="matched")
        response = niquests.get("https://api.example.test/café au lait?page=2")

    assert response.text == "matched"
    route.assert_called_once()


@pytest.mark.parametrize(
    "matcher",
    [
        re.compile(r"^https://api\.example\.test/caf%C3%A9$"),
        nmock.endswith("/caf%C3%A9"),
    ],
)
def test_nonliteral_url_matchers_receive_prepared_url(matcher):
    with MockRouter() as router:
        route = router.get(matcher).respond(text="matched")
        response = niquests.get("https://api.example.test/café")

    assert response.text == "matched"
    route.assert_called_once()


def test_url_normalization_preserves_escaped_path_separator():
    with MockRouter() as router:
        route = router.get("https://api.example.test/a%2Fb").respond(text="escaped")
        response = niquests.get("https://api.example.test/a%2Fb")
        with pytest.raises(nmock.NoMockAddress):
            niquests.get("https://api.example.test/a/b")

    assert response.text == "escaped"
    route.assert_called_once()


def test_async_literal_url_matches_niquests_preparation():
    async def run():
        async with MockRouter() as router:
            route = router.get("https://api.example.test/café au lait").respond(text="matched")
            response = await niquests.arequest("GET", "https://api.example.test/café au lait")

        assert response.text == "matched"
        route.assert_called_once_with(url="https://api.example.test/café au lait")

    asyncio.run(run())


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("https://api.example.test:8443/users", "api.example.test"),
        ("https://user:password@api.example.test/users", "api.example.test"),
        ("http://[::1]:8080/users", "::1"),
        ("https://API.EXAMPLE.TEST/users", "api.example.test"),
    ],
)
def test_host_matcher_uses_hostname_without_authority_components(url, host):
    with MockRouter() as router:
        route = router.get(nmock.M(host=host, path="/users")).respond(text="matched")
        response = niquests.get(url)

    assert response.text == "matched"
    route.assert_called_once_with(host=host)


@pytest.mark.parametrize(
    "host",
    [
        re.compile(r"^api\.example\.test$"),
        nmock.endswith("example.test"),
    ],
)
def test_nonliteral_host_matcher_receives_hostname(host):
    with MockRouter() as router:
        route = router.get(nmock.M(host=host)).respond(text="matched")
        response = niquests.get("https://user:password@api.example.test:8443/users")

    assert response.text == "matched"
    route.assert_called_once_with(host=host)


def test_host_matcher_does_not_match_hostname_in_userinfo():
    with MockRouter() as router:
        route = router.get(nmock.M(host=nmock.startswith("api.example.test"))).respond()
        with pytest.raises(nmock.NoMockAddress):
            niquests.get("https://api.example.test@other.example.test/users")

    route.assert_not_called()
