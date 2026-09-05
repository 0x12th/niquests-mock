import pytest

pytest_plugins = ("pytester",)


@pytest.mark.parametrize("fixture_name", ["niquests_mock", "respx_mock"])
@pytest.mark.parametrize("phase", ["setup", "call"])
@pytest.mark.parametrize(
    ("outcome", "statement"),
    [
        ("failed", 'pytest.fail("original failure")'),
        ("skipped", 'pytest.skip("original skip")'),
        ("xfailed", 'pytest.xfail("original xfail")'),
    ],
)
def test_unused_routes_do_not_obscure_unsuccessful_tests(
    pytester: pytest.Pytester, fixture_name: str, phase: str, outcome: str, statement: str
) -> None:
    pytester.makepyfile(
        f"""
        import pytest
        from niquests import Session, AsyncSession
        from niquests_mock import MockRouter

        original_sync_send = Session.send
        original_async_send = AsyncSession.send

        @pytest.fixture
        def configured_router({fixture_name}):
            {fixture_name}.get("https://example.test/unused").respond()
            {statement if phase == "setup" else "pass"}
            return {fixture_name}

        @pytest.mark.niquests_mock(assert_all_called=True)
        def test_unsuccessful(configured_router):
            {statement if phase == "call" else "pass"}

        def test_cleanup():
            assert MockRouter.current_or_none() is None
            assert Session.send is original_sync_send
            assert AsyncSession.send is original_async_send
        """
    )

    result = pytester.runpytest("-q")

    expected = {"errors" if phase == "setup" and outcome == "failed" else outcome: 1}
    result.assert_outcomes(passed=1, **expected)
    assert "AllMockedAssertionError" not in result.stdout.str()
    if outcome == "failed":
        result.stdout.fnmatch_lines(["*Failed: original failure*"])


@pytest.mark.parametrize("fixture_name", ["niquests_mock", "respx_mock"])
@pytest.mark.parametrize("assert_all_called", [True, False])
@pytest.mark.parametrize("call_route", [True, False])
def test_successful_tests_still_validate_routes(
    pytester: pytest.Pytester, fixture_name: str, *, assert_all_called: bool, call_route: bool
) -> None:
    pytester.makepyfile(
        f"""
        import niquests
        import pytest
        from niquests_mock import MockRouter

        original_sync_send = niquests.Session.send
        original_async_send = niquests.AsyncSession.send

        @pytest.mark.niquests_mock(assert_all_called={assert_all_called})
        def test_successful({fixture_name}):
            route = {fixture_name}.get("https://example.test/route").respond()
            if {call_route}:
                assert niquests.get("https://example.test/route").status_code == 200
                assert route.called

        def test_cleanup():
            assert MockRouter.current_or_none() is None
            assert niquests.Session.send is original_sync_send
            assert niquests.AsyncSession.send is original_async_send
        """
    )

    result = pytester.runpytest("-q")

    errors = int(assert_all_called and not call_route)
    result.assert_outcomes(passed=2, errors=errors)
    if errors:
        result.stdout.fnmatch_lines(["*AllMockedAssertionError: Routes not called:*"])
