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
            async with await session.get("https://example.test/stream", stream=True) as managed:
                assert await managed.content == body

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

        async def callback(request):
            started.set()
            await waiting.wait()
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
                with pytest.raises(asyncio.CancelledError) as caught:
                    await task
            route.assert_called_once()
            assert route.calls[0].exception is caught.value
            assert route.calls[0].response is None
        assert MockRouter.current_or_none() is None

    asyncio.run(run())
