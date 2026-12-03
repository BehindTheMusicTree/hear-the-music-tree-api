from unittest.mock import MagicMock, patch

import pytest
import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from the_music_tree_api_kit.exception.validation.app.AppValidationException import AppValidationException
from the_music_tree_api_kit.exception.validation.FieldValidationErrorCode import FieldValidationErrorCode

from hear import settings
from hear.serializer.field.TrackFileField import TrackFileField


@pytest.fixture
def field():
    track_field = TrackFileField()
    track_field.url_field = MagicMock()
    track_field.file_field = MagicMock()
    with patch.object(track_field, "get_error_field_name", return_value="file"):
        yield track_field


def _response(headers, chunks=(b"abc", b"")):
    response = MagicMock(headers=headers)
    response.iter_content.return_value = list(chunks)
    return response


@pytest.mark.parametrize(
    "url, headers, expected_name",
    [
        ("http://host/track.mp3", {"Content-Length": "3"}, "track.mp3"),
        ("http://host/", {"Content-Type": "audio/mpeg"}, "downloaded_track.mp3"),
        ("http://host/track", {"Content-Type": "audio/.wav"}, "track.wav"),
        ("http://host/track", {"Content-Type": "audio/flac"}, "track.flac"),
        ("http://host/x", {"Content-Disposition": 'attachment; filename="named.mp3"'}, "named.mp3"),
    ],
)
def test_download_then_file_named_from_response(field, url, headers, expected_name):
    with patch("requests.get", return_value=_response(headers)):
        downloaded = field._download_file_from_url(url)
    try:
        assert downloaded.name == expected_name
        assert downloaded.read() == b"abc"
    finally:
        downloaded.close()


@pytest.mark.parametrize("error", [requests.Timeout(), requests.RequestException(), RuntimeError()])
def test_download_failure_then_validation_error(field, error):
    with patch("requests.get", side_effect=error), pytest.raises(AppValidationException):
        field._download_file_from_url("http://host/track.mp3")


def test_download_without_known_extension_then_validation_error(field):
    with patch("requests.get", return_value=_response({})), pytest.raises(AppValidationException):
        field._download_file_from_url("http://host/track")


@pytest.mark.parametrize("data", [None, ""])
def test_empty_value_when_nullable_then_none(field, data):
    assert field.to_internal_value(data) is None


def test_url_then_downloaded_file(field):
    with patch.object(field, "_download_file_from_url") as download:
        assert field.to_internal_value("http://host/track.mp3") is download.return_value


@pytest.mark.parametrize("failing_field", ["url_field", "file_field"])
def test_rejected_url_or_download_then_validation_error(field, failing_field):
    getattr(field, failing_field).run_validators.side_effect = AppValidationException(
        field_name="file", message="rejected", field_validation_error_code=FieldValidationErrorCode.URL_REQUEST_FAILED
    )
    with patch.object(field, "_download_file_from_url"), pytest.raises(AppValidationException):
        field.to_internal_value("http://host/track.mp3")


def test_upload_with_long_name_then_name_truncated(field):
    upload = SimpleUploadedFile("track.mp3", b"x")
    field.file_field.to_internal_value.return_value = upload
    with patch.object(settings, "UPLOADED_TRACK_FILENAME_LEN_MAX", 5):
        assert field.to_internal_value(upload).name == "k.mp3"


def test_rejected_upload_then_validation_error(field):
    field.file_field.run_validators.side_effect = AppValidationException(
        field_name="file", message="rejected", field_validation_error_code=FieldValidationErrorCode.URL_REQUEST_FAILED
    )
    with pytest.raises(AppValidationException):
        field.to_internal_value(SimpleUploadedFile("track.mp3", b"x"))


@pytest.mark.parametrize(
    "value, expected", [(None, ""), ("raw", "raw"), (MagicMock(url="/media/a"), "/media/a"), (object(), "")]
)
def test_representation_then_string(field, value, expected):
    assert field.to_representation(value) == expected
