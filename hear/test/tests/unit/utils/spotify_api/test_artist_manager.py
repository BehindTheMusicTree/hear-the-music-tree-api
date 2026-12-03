import importlib
from unittest.mock import MagicMock, patch

import pytest
from django.core.exceptions import ObjectDoesNotExist

manager_module = importlib.import_module("hear.utils.spotify_api.managers.SpotifyApiArtistManager")


def _manager(client):
    with patch.object(manager_module, "get_spotify_client", return_value=client):
        return manager_module.SpotifyApiArtistManager()


@pytest.fixture
def objects():
    with patch.object(manager_module.SpotifyArtist, "objects") as mocked:
        yield mocked


def test_batch_fetch_without_client_then_empty():
    assert _manager(None).batch_fetch_artist_details(["a"], None) == {}


def test_batch_fetch_then_none_artists_skipped():
    client = MagicMock()
    client.spotify.artists.return_value = {"artists": [{"id": "a"}, None]}
    assert _manager(client).batch_fetch_artist_details(["a", "b"], None) == {"a": {"id": "a"}}


@pytest.mark.parametrize("response", [None, {}])
def test_batch_fetch_incomplete_response_then_empty(response):
    client = MagicMock()
    client.spotify.artists.return_value = response
    assert _manager(client).batch_fetch_artist_details(["a"], None) == {}


def test_batch_fetch_failing_batch_then_next_batch_fetched():
    client = MagicMock()
    client.spotify.artists.side_effect = [RuntimeError("boom"), {"artists": [{"id": "z"}]}]
    ids = [str(index) for index in range(51)]
    assert _manager(client).batch_fetch_artist_details(ids, None) == {"z": {"id": "z"}}


def test_existing_artist_with_new_details_then_updated(objects):
    artist = _manager(MagicMock()).create_spotify_artist_instance_from_dict("a", {}, {"a": {"genres": ["rock"]}})
    assert artist.genres == ["rock"]
    artist.save.assert_called_once_with(update_fields=["genres", "images"])


def test_existing_artist_without_new_data_then_not_saved(objects):
    artist = _manager(MagicMock()).create_spotify_artist_instance_from_dict("a", {})
    artist.save.assert_not_called()


def test_unknown_artist_then_created_with_defaults(objects):
    objects.get.side_effect = ObjectDoesNotExist
    artist = _manager(MagicMock()).create_spotify_artist_instance_from_dict("a", {})
    assert artist is objects.create.return_value
    objects.create.assert_called_once_with(spotify_id="a", name="Unknown Artist", popularity=0, genres=[], images=[])
