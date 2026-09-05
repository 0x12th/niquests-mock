import asyncio

import niquests
import pytest

from niquests_mock import MockRouter


@pytest.mark.parametrize("asynchronous", [False, True])
def test_session_pipeline_preserves_hooks_redirects_and_cookies(asynchronous):
    seen = []

    def hook(response, **kwargs):
        seen.append(response.status_code)
        return response

    async def run():
        with MockRouter() as router:
            first = router.post("https://example.test/start").respond(
                302,
                headers={"Location": "/finish", "Set-Cookie": "header=value; Path=/"},
                cookies={"explicit": "cookie"},
            )
            last = router.get("https://example.test/finish").respond(text="done")
            if asynchronous:
                async with niquests.AsyncSession() as session:
                    response = await session.post(
                        "https://example.test/start", hooks={"response": [hook]}
                    )
                    jar = session.cookies
            else:
                with niquests.Session() as session:
                    response = session.post(
                        "https://example.test/start", hooks={"response": [hook]}
                    )
                    jar = session.cookies
            assert response.text == "done"
            assert response.history == [first.calls[0].response]
            assert seen == [302, 200]
            assert jar.get("header") == "value"
            assert jar.get("explicit") == "cookie"
            first_response = first.calls[0].response
            assert first_response is not None
            assert first_response.cookies.get("header") == "value"
            headers = last.calls[0].request.headers
            assert headers is not None
            cookie_header = headers["Cookie"]
            assert isinstance(cookie_header, str)
            assert "header=value" in cookie_header
            assert "explicit=cookie" in cookie_header

    asyncio.run(run())


def test_callback_type_error_is_not_retried():
    error = TypeError("callback failed")
    attempts = []

    def callback(request):
        attempts.append(request)
        raise error

    with MockRouter() as router:
        route = router.get("https://example.test/error").mock(side_effect=callback)
        with pytest.raises(TypeError) as caught:
            niquests.get("https://example.test/error")
        assert caught.value is error
        assert len(attempts) == 1
        assert route.call_count == 1


def test_default_response_has_empty_bytes_content():
    with MockRouter() as router:
        router.get("https://example.test/empty").respond()
        response = niquests.get("https://example.test/empty")
    assert response.content == b""


@pytest.mark.parametrize("asynchronous", [False, True])
def test_redirect_controls_and_limits(asynchronous):
    async def run():
        with MockRouter() as router:
            route = router.get("https://example.test/loop").respond(
                302, headers={"Location": "/loop"}
            )
            if asynchronous:
                async with niquests.AsyncSession() as session:
                    session.max_redirects = 2
                    response = await session.get("https://example.test/loop", allow_redirects=False)
                    assert response.next is not None
                    with pytest.raises(niquests.exceptions.TooManyRedirects):
                        await session.get("https://example.test/loop")
            else:
                with niquests.Session() as session:
                    session.max_redirects = 2
                    response = session.get("https://example.test/loop", allow_redirects=False)
                    assert response.next is not None
                    with pytest.raises(niquests.exceptions.TooManyRedirects):
                        session.get("https://example.test/loop")
            assert route.call_count == 4

    asyncio.run(run())


@pytest.mark.parametrize("asynchronous", [False, True])
def test_custom_adapter_override_is_intercepted(asynchronous):
    from niquests.adapters import AsyncHTTPAdapter, HTTPAdapter

    from niquests_mock import NoMockAddress, build_response

    class CustomAdapter(HTTPAdapter):
        def send(self, request, *_args, **_kwargs):
            return build_response(request, text="custom")

    class CustomAsyncAdapter(AsyncHTTPAdapter):
        async def send(self, request, *_args, **_kwargs):
            from niquests_mock.responses import as_async_response

            return as_async_response(build_response(request, text="custom"))

    async def run():
        with MockRouter() as router:
            route = router.get("https://example.test/custom").respond(text="mocked")
            router.get("https://example.test/live").pass_through()
            if asynchronous:
                async with niquests.AsyncSession() as session:
                    session.mount("https://", CustomAsyncAdapter())
                    assert (await session.get("https://example.test/custom")).text == "mocked"
                    assert (await session.get("https://example.test/live")).text == "custom"
                    with pytest.raises(NoMockAddress):
                        await session.get("https://example.test/unmatched")
            else:
                with niquests.Session() as session:
                    session.mount("https://", CustomAdapter())
                    assert session.get("https://example.test/custom").text == "mocked"
                    assert session.get("https://example.test/live").text == "custom"
                    with pytest.raises(NoMockAddress):
                        session.get("https://example.test/unmatched")
            route.assert_called_once()

    asyncio.run(run())


@pytest.mark.parametrize("body", [b"", b"first\nsecond\n", "snowman ☃".encode()])
def test_async_stream_supports_real_response_reading_and_close(body):
    from niquests.models import AsyncResponse

    async def run():
        async with niquests.AsyncSession() as session, MockRouter() as router:
            route = router.get("https://example.test/stream").respond(content=body)
            response = await session.get("https://example.test/stream", stream=True)
            assert isinstance(response, AsyncResponse)
            assert response is route.calls[0].response
            chunks = [chunk async for chunk in await response.iter_content(chunk_size=2)]
            assert b"".join(chunks) == body
            await response.close()
            cached = await session.get("https://example.test/stream", stream=True)
            assert await cached.content == body
            await cached.close()

    asyncio.run(run())


def test_async_stream_context_manager():
    import inspect

    from niquests.models import AsyncResponse

    if not inspect.iscoroutinefunction(AsyncResponse.__aenter__):
        pytest.skip("niquests 3.17 has a synchronous AsyncResponse.__aenter__")

    async def run():
        async with niquests.AsyncSession() as session, MockRouter() as router:
            router.get("https://example.test/stream").respond(text="managed")
            async with await session.get("https://example.test/stream", stream=True) as managed:
                assert await managed.content == b"managed"

    asyncio.run(run())


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("fails", [False, True])
def test_pass_through_records_transport_outcome(monkeypatch, asynchronous, fails):
    from niquests.adapters import AsyncHTTPAdapter, HTTPAdapter

    from niquests_mock import build_response

    error = niquests.exceptions.ConnectionError("transport failed")

    def transport(adapter, request, **kwargs):
        if fails:
            raise error
        return build_response(request, text="live")

    async def async_transport(adapter, request, **kwargs):
        return transport(adapter, request, **kwargs)

    monkeypatch.setattr(HTTPAdapter, "send", transport)
    monkeypatch.setattr(AsyncHTTPAdapter, "send", async_transport)

    async def run():
        with MockRouter() as router:
            route = router.get("https://example.test/live").pass_through()

            async def send():
                if asynchronous:
                    return await niquests.arequest("GET", "https://example.test/live")
                return niquests.get("https://example.test/live")

            if fails:
                with pytest.raises(niquests.exceptions.ConnectionError) as caught:
                    await send()
                assert caught.value is error
                assert route.calls[0].exception is error
                assert route.calls[0].response is None
            else:
                response = await send()
                assert route.calls[0].response is response
                assert route.calls[0].exception is None
            route.assert_called_once()
            assert router.calls[0] is route.calls[0]

    asyncio.run(run())


def test_concurrent_pass_through_outcomes_stay_with_their_requests(monkeypatch):
    from niquests.adapters import AsyncHTTPAdapter

    from niquests_mock import build_response

    async def run():
        first_started = asyncio.Event()
        release_first = asyncio.Event()

        async def transport(adapter, request, **kwargs):
            if request.url.endswith("/first"):
                first_started.set()
                await release_first.wait()
            else:
                release_first.set()
            return build_response(request, text=request.url)

        monkeypatch.setattr(AsyncHTTPAdapter, "send", transport)
        with MockRouter() as router:
            route = router.get(host="example.test").pass_through()
            async with niquests.AsyncSession() as session:
                first = asyncio.create_task(session.get("https://example.test/first"))
                await asyncio.wait_for(first_started.wait(), timeout=2)
                second = await session.get("https://example.test/second")
                first_response = await first
            assert route.call_count == 2
            assert route.calls[0].response is first_response
            assert route.calls[1].response is second
            assert [call.response.url for call in route.calls if call.response is not None] == [
                "https://example.test/first",
                "https://example.test/second",
            ]

    asyncio.run(run())


@pytest.mark.parametrize("pass_through", [False, True])
def test_cancelled_async_call_records_cancellation(monkeypatch, pass_through):
    from niquests.adapters import AsyncHTTPAdapter

    async def run():
        started = asyncio.Event()
        waiting = asyncio.Event()
        cancellations = []

        async def callback(request):
            started.set()
            try:
                await waiting.wait()
            except asyncio.CancelledError as exc:
                cancellations.append(exc)
                raise
            raise AssertionError("cancelled call resumed")

        async def transport(adapter, request, **kwargs):
            return await callback(request)

        monkeypatch.setattr(AsyncHTTPAdapter, "send", transport)
        with MockRouter() as router:
            route = router.get("https://example.test/cancel")
            if pass_through:
                route.pass_through()
            else:
                route.mock(side_effect=callback)
            async with niquests.AsyncSession() as session:
                task = asyncio.create_task(session.get("https://example.test/cancel"))
                await asyncio.wait_for(started.wait(), timeout=2)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert task.cancelled()
            route.assert_called_once()
            # Python 3.10 may copy cancellation when it crosses a Task boundary.
            assert len(cancellations) == 1
            assert route.calls[0].exception is cancellations[0]
            assert route.calls[0].response is None
        assert MockRouter.current_or_none() is None

    asyncio.run(run())


@pytest.mark.parametrize("asynchronous", [False, True])
def test_response_cookie_lookup_is_unambiguous(asynchronous):
    async def run():
        with MockRouter() as router:
            router.get("https://example.test/cookies").respond(cookies={"foo": "bar"})
            if asynchronous:
                response = await niquests.arequest("GET", "https://example.test/cookies")
            else:
                response = niquests.get("https://example.test/cookies")
            assert response.cookies["foo"] == "bar"
            assert len(response.cookies) == 1

    asyncio.run(run())


def test_return_value_cookie_attributes_survive_session_extraction():
    from niquests.cookies import create_cookie
    from niquests.models import Response

    response = Response()
    response.status_code = 200
    response.cookies.set_cookie(
        create_cookie(
            "restricted",
            "value",
            domain="example.test",
            path="/private",
            secure=True,
            expires=2000000000,
            rest={"HttpOnly": None, "SameSite": "Strict"},
        )
    )
    with MockRouter() as router, niquests.Session() as session:
        router.get("https://example.test/private").mock(return_value=response)
        session.get("https://example.test/private")
        cookie = next(iter(session.cookies))
        assert cookie.expires == 2000000000
        assert cookie.has_nonstandard_attr("HttpOnly")
        assert cookie.get_nonstandard_attr("SameSite") == "Strict"
        assert cookie.secure
        assert cookie.path == "/private"


def test_async_stream_text_json_and_lines():
    async def run():
        async with niquests.AsyncSession() as session, MockRouter() as router:
            router.get("https://example.test/lines").respond(text="first\n☃\n")
            router.get("https://example.test/json").respond(json={"ok": True})
            response = await session.get("https://example.test/lines", stream=True)
            assert [line async for line in response.iter_lines(decode_unicode=True)] == [
                "first",
                "☃",
            ]
            await response.close()
            response = await session.get("https://example.test/lines", stream=True)
            assert await response.text == "first\n☃\n"
            await response.close()
            response = await session.get("https://example.test/json", stream=True)
            assert await response.json() == {"ok": True}
            await response.close()

    asyncio.run(run())


@pytest.mark.parametrize("asynchronous", [False, True])
def test_live_pass_through_records_response(asynchronous):
    from test_api import local_http_url

    async def run():
        with local_http_url() as url, MockRouter() as router:
            route = router.get(url).pass_through()
            if asynchronous:
                response = await niquests.arequest("GET", url)
            else:
                response = niquests.get(url)
            assert response.text == "live"
            assert route.calls[0].response is response
            assert route.calls[0].exception is None

    asyncio.run(run())
