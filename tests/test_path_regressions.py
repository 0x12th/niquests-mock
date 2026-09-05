import niquests
import pytest

from niquests_mock import MockRouter, NoMockAddress


@pytest.mark.parametrize("path", ["/items;version=2", "/items;version=2/details;view=full"])
def test_path_matcher_preserves_semicolon_segments(path):
    with MockRouter() as router:
        route = router.get(path=path).respond(text="matched")
        response = niquests.get(f"https://example.test{path}?page=1")

    assert response.text == "matched"
    route.assert_called_once_with(path=path)


def test_path_matcher_does_not_discard_semicolon_suffix():
    with MockRouter() as router:
        route = router.get(path="/items").respond()
        with pytest.raises(NoMockAddress):
            niquests.get("https://example.test/items;version=2")

    route.assert_not_called()
