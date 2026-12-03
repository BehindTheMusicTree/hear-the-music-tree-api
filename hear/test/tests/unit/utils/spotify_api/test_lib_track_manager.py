import importlib
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone

from hear.exception import spotify as spotify_exception

manager_module = importlib.import_module("hear.utils.spotify_api.managers.SpotifyApiLibTrackManager")

SEARCH_RESULT = {"tracks": {"items": [{"id": "track1"}, {"name": "without id"}]}}
SPOTIFY_ERRORS = [
    spotify_exception.SpotifyResourceNotFoundException("missing"),
    spotify_exception.SpotifyRateLimitException("slow down"),
    spotify_exception.SpotifyException("failed"),
    RuntimeError("boom"),
]


def _manager(client):
    with patch.object(manager_module, "get_spotify_client", return_value=client):
        return manager_module.SpotifyApiLibTrackManager()


def _user(token="token", last_synced_at=None):
    return MagicMock(spotify_access_token=token, spotify_library_last_synced_at=last_synced_at)


def _page(*items):
    return {"items": list(items), "total": len(items)}


@pytest.fixture
def objects():
    with patch.object(manager_module.SpotifyLibTrack, "objects") as mocked:
        mocked.get.side_effect = ObjectDoesNotExist
        mocked.filter.return_value.first.return_value = None
        mocked.values_list.return_value = []
        yield mocked


@pytest.fixture
def create_track():
    with patch.object(manager_module.utils, "create_spotify_lib_track_instance_from_dict") as mocked:
        yield mocked


class TestSpotifyDisabled:
    def test_get_or_create_without_client_then_none(self):
        assert _manager(None).get_or_create_spotify_lib_track(_user(), "track1") is None

    def test_search_without_client_then_empty(self):
        assert _manager(None).search_spotify_lib_tracks(_user(), "query") == []

    def test_retrieve_by_isrc_without_client_then_none(self):
        assert _manager(None).retrieve_track_by_isrc("isrc") is None

    def test_quick_sync_without_client_then_empty(self):
        assert _manager(None).quick_sync(_user()) == []

    def test_full_sync_without_client_then_empty(self):
        assert _manager(None).full_sync(_user()) == []


class TestGetOrCreate:
    def test_existing_track_then_returned_without_api_call(self, objects):
        client = MagicMock()
        objects.get.side_effect = None
        result = _manager(client).get_or_create_spotify_lib_track(_user(), "track1")
        assert result is objects.get.return_value
        client.retrieve_track_by_id.assert_not_called()

    def test_unknown_track_found_on_spotify_then_created(self, objects, create_track):
        result = _manager(MagicMock()).get_or_create_spotify_lib_track(_user(), "track1")
        assert result is create_track.return_value

    def test_empty_spotify_data_then_none(self, objects, create_track):
        client = MagicMock()
        client.retrieve_track_by_id.return_value = {}
        assert _manager(client).get_or_create_spotify_lib_track(_user(), "track1") is None
        create_track.assert_not_called()

    @pytest.mark.parametrize("error", SPOTIFY_ERRORS)
    def test_retrieval_error_then_none(self, objects, error):
        client = MagicMock()
        client.retrieve_track_by_id.side_effect = error
        assert _manager(client).get_or_create_spotify_lib_track(_user(), "track1") is None


class TestSearch:
    def test_results_then_only_items_with_id_created(self, create_track):
        client = MagicMock()
        client.search_track.return_value = SEARCH_RESULT
        result = _manager(client).search_spotify_lib_tracks(_user(), "query")
        assert result == [create_track.return_value]

    @pytest.mark.parametrize("response", [None, {}, {"tracks": {}}])
    def test_incomplete_response_then_empty(self, response):
        client = MagicMock()
        client.search_track.return_value = response
        assert _manager(client).search_spotify_lib_tracks(_user(), "query") == []

    @pytest.mark.parametrize("error", SPOTIFY_ERRORS)
    def test_search_error_then_empty(self, error):
        client = MagicMock()
        client.search_track.side_effect = error
        assert _manager(client).search_spotify_lib_tracks(_user(), "query") == []


class TestRetrieveByIsrc:
    def test_result_with_id_then_created_track(self, create_track):
        client = MagicMock()
        client.search_track.return_value = SEARCH_RESULT
        assert _manager(client).retrieve_track_by_isrc("isrc") is create_track.return_value

    @pytest.mark.parametrize("response", [None, {}, {"tracks": {}}, {"tracks": {"items": [{}]}}])
    def test_no_usable_result_then_none(self, response):
        client = MagicMock()
        client.search_track.return_value = response
        assert _manager(client).retrieve_track_by_isrc("isrc") is None

    def test_search_error_then_none(self):
        client = MagicMock()
        client.search_track.side_effect = RuntimeError("boom")
        assert _manager(client).retrieve_track_by_isrc("isrc") is None


class TestQuickSync:
    def test_user_without_token_then_no_api_call(self):
        client = MagicMock()
        assert _manager(client).quick_sync(_user(token=None)) == []
        client.get_user_saved_tracks.assert_not_called()

    def test_new_track_then_created_and_sync_time_saved(self, objects, create_track):
        client = MagicMock()
        added_at = timezone.now().isoformat()
        client.get_user_saved_tracks.side_effect = [
            _page({}, {"track": {"name": "no id"}}, {"track": {"id": "track1"}, "added_at": added_at}),
            _page(),
        ]
        user = _user()
        assert _manager(client).quick_sync(user) == [create_track.return_value]
        user.save.assert_called_once_with(update_fields=["spotify_library_last_synced_at"])

    def test_existing_track_then_marked_present(self, objects):
        existing = MagicMock(is_removed=True)
        objects.filter.return_value.first.return_value = existing
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = [_page({"track": {"id": "track1"}}), _page()]
        assert _manager(client).quick_sync(_user()) == [existing]
        assert existing.is_removed is False

    def test_creation_returning_nothing_then_sync_time_unchanged(self, objects, create_track):
        create_track.return_value = None
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = [_page({"track": {"id": "track1"}}), _page()]
        user = _user()
        assert _manager(client).quick_sync(user) == []
        user.save.assert_not_called()

    def test_track_older_than_last_sync_then_stops(self, objects):
        last_synced_at = timezone.now()
        added_at = (last_synced_at - timedelta(days=1)).isoformat()
        client = MagicMock()
        client.get_user_saved_tracks.return_value = _page({"track": {"id": "track1"}, "added_at": added_at})
        assert _manager(client).quick_sync(_user(last_synced_at=last_synced_at)) == []
        client.get_user_saved_tracks.assert_called_once()

    @pytest.mark.parametrize("error", SPOTIFY_ERRORS)
    def test_api_error_then_empty(self, error):
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = error
        assert _manager(client).quick_sync(_user()) == []


class TestFullSync:
    def test_user_without_token_then_no_api_call(self):
        client = MagicMock()
        assert _manager(client).full_sync(_user(token=None)) == []
        client.get_user_saved_tracks.assert_not_called()

    def test_new_track_then_created(self, objects, create_track):
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = [
            _page({}, {"track": {"name": "no id"}}, {"track": {"id": "track1"}}),
            _page(),
        ]
        assert _manager(client).full_sync(_user()) == [create_track.return_value]

    def test_creation_returning_nothing_then_empty(self, objects, create_track):
        create_track.return_value = None
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = [_page({"track": {"id": "track1"}}), _page()]
        assert _manager(client).full_sync(_user()) == []

    def test_unchanged_track_then_kept_without_recreation(self, objects, create_track):
        existing = MagicMock(popularity=1, duration_ms=2)
        existing.name = "name"
        objects.filter.return_value.first.return_value = existing
        data = {"id": "track1", "name": "name", "popularity": 1, "duration_ms": 2}
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = [_page({"track": data}), _page()]
        assert _manager(client).full_sync(_user()) == [existing]
        create_track.assert_not_called()

    def test_changed_track_then_recreated(self, objects, create_track):
        objects.filter.return_value.first.return_value = MagicMock()
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = [_page({"track": {"id": "track1", "name": "new"}}), _page()]
        assert _manager(client).full_sync(_user()) == [create_track.return_value]

    def test_track_absent_from_library_then_marked_removed(self, objects):
        objects.values_list.return_value = ["gone"]
        client = MagicMock()
        client.get_user_saved_tracks.return_value = _page()
        _manager(client).full_sync(_user())
        objects.filter.assert_called_once_with(spotify_id__in={"gone"})
        objects.filter.return_value.update.assert_called_once_with(is_removed=True)

    @pytest.mark.parametrize("error", SPOTIFY_ERRORS)
    def test_api_error_then_empty(self, objects, error):
        client = MagicMock()
        client.get_user_saved_tracks.side_effect = error
        assert _manager(client).full_sync(_user()) == []
