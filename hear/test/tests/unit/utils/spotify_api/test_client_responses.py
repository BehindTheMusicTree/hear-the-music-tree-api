from unittest.mock import MagicMock, patch

import pytest
from spotipy.exceptions import SpotifyException as SpotipyException

from hear import settings
from hear.exception import spotify as spotify_exception
from hear.utils.spotify_api.SpotifyClient import SpotifyClient, get_spotify_client


def _client():
    client = object.__new__(SpotifyClient)
    client.spotify = MagicMock()
    client.auth_manager = MagicMock()
    return client


COLLECTION_CALLS = [
    ("search_track", ("query",), "search", {"tracks": {"items": []}}),
    ("search_tracks", ("token", "query"), "search", {"tracks": {"items": []}}),
    ("get_user_saved_tracks", ("token",), "current_user_saved_tracks", {"items": []}),
    ("get_user_playlists", ("token",), "current_user_playlists", {"items": []}),
    ("get_playlist_tracks", ("token", "playlist"), "playlist_tracks", {"items": []}),
]
ALL_CALLS = [(method, args, api) for method, args, api, _ in COLLECTION_CALLS] + [
    ("retrieve_track_by_id", ("track",), "track"),
    ("get_track", ("token", "track"), "track"),
    ("get_user_profile", ("token",), "current_user"),
]
TOKEN_CALLS = [("get_access_token_from_code", "get_access_token"), ("refresh_access_token", "refresh_access_token")]


def test_spotify_disabled_then_no_client():
    with patch.object(settings, "SPOTIFY_ENABLED", False, create=True):
        assert get_spotify_client() is None


@pytest.mark.parametrize("method, args, api, empty", COLLECTION_CALLS)
def test_empty_collection_response_then_empty_structure(method, args, api, empty):
    client = _client()
    getattr(client.spotify, api).return_value = None
    assert getattr(client, method)(*args) == empty


@pytest.mark.parametrize("method, args, api, empty", COLLECTION_CALLS)
def test_collection_response_then_returned(method, args, api, empty):
    client = _client()
    response = {"items": [1]}
    getattr(client.spotify, api).return_value = response
    assert getattr(client, method)(*args) == response


@pytest.mark.parametrize("method, args, api", ALL_CALLS)
def test_api_failure_then_spotify_exception(method, args, api):
    client = _client()
    getattr(client.spotify, api).side_effect = RuntimeError("boom")
    with pytest.raises(spotify_exception.SpotifyException):
        getattr(client, method)(*args)


@pytest.mark.parametrize("method, args, api", ALL_CALLS[len(COLLECTION_CALLS) :])
def test_single_resource_response_then_returned(method, args, api):
    client = _client()
    getattr(client.spotify, api).return_value = {"id": "x"}
    assert getattr(client, method)(*args) == {"id": "x"}


def test_empty_track_then_not_found():
    client = _client()
    client.spotify.track.return_value = None
    with pytest.raises(spotify_exception.SpotifyResourceNotFoundException):
        client.retrieve_track_by_id("track")


@pytest.mark.parametrize(
    "status, expected",
    [(404, spotify_exception.SpotifyResourceNotFoundException), (500, spotify_exception.SpotifyException)],
)
def test_spotipy_error_status_then_mapped_exception(status, expected):
    client = _client()
    client.spotify.track.side_effect = SpotipyException(status, -1, "error")
    with pytest.raises(expected) as raised:
        client.retrieve_track_by_id("track")
    assert type(raised.value) is expected


@pytest.mark.parametrize("method, api", TOKEN_CALLS)
def test_token_response_then_returned(method, api):
    client = _client()
    getattr(client.auth_manager, api).return_value = {"access_token": "a"}
    assert getattr(client, method)("value") == {"access_token": "a"}


@pytest.mark.parametrize("method, api", TOKEN_CALLS)
def test_missing_token_then_authentication_exception(method, api):
    client = _client()
    getattr(client.auth_manager, api).return_value = None
    with pytest.raises(spotify_exception.SpotifyAuthenticationException):
        getattr(client, method)("value")


@pytest.mark.parametrize("method, api", TOKEN_CALLS)
def test_invalid_client_error_then_detail_code(method, api):
    client = _client()
    getattr(client.auth_manager, api).side_effect = RuntimeError("invalid_client")
    with pytest.raises(spotify_exception.SpotifyAuthenticationException) as raised:
        getattr(client, method)("value")
    assert raised.value.detail_code == "spotify_invalid_client"
