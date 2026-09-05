from collections.abc import Generator, Iterator
from typing import TypedDict, cast

import pytest

from niquests_mock import MockRouter


class RouterKwargs(TypedDict, total=False):
    assert_all_mocked: bool
    assert_all_called: bool
    base_url: str | None


_ALLOWED_MARKER_KWARGS = frozenset(RouterKwargs.__annotations__)
_TEST_REPORTS = pytest.StashKey[dict[str, pytest.TestReport]]()


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_makereport(
    item: pytest.Item,
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    report = yield
    if report.when is not None:
        item.stash.setdefault(_TEST_REPORTS, {})[report.when] = report
    return report


def _router_kwargs_from_marker(request: pytest.FixtureRequest) -> RouterKwargs:
    marker = request.node.get_closest_marker("niquests_mock")
    if marker is None:
        return {}

    kwargs = dict(marker.kwargs)
    unknown = sorted(set(kwargs) - _ALLOWED_MARKER_KWARGS)
    if unknown:
        unknown_keys = ", ".join(unknown)
        allowed_keys = ", ".join(sorted(_ALLOWED_MARKER_KWARGS))
        raise pytest.UsageError(
            f"Unknown niquests_mock marker kwargs: {unknown_keys}. Allowed kwargs: {allowed_keys}"
        )
    return cast("RouterKwargs", kwargs)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "niquests_mock(**kwargs): configure the niquests_mock fixture/router defaults for a test.",
    )


@pytest.fixture
def niquests_mock(request: pytest.FixtureRequest) -> Iterator[MockRouter]:
    kwargs = _router_kwargs_from_marker(request)
    mock_router = MockRouter(
        assert_all_mocked=kwargs.get("assert_all_mocked", True),
        assert_all_called=kwargs.get("assert_all_called", False),
        base_url=kwargs.get("base_url"),
    )
    mock_router.start()
    try:
        yield mock_router
    finally:
        mock_router.stop()

    # Pytest resumes yield fixtures normally even when setup or the test failed.
    reports = request.node.stash.get(_TEST_REPORTS, {})
    if all(phase in reports and reports[phase].passed for phase in ("setup", "call")):
        mock_router.assert_all()


@pytest.fixture
def respx_mock(niquests_mock: MockRouter) -> MockRouter:
    return niquests_mock
