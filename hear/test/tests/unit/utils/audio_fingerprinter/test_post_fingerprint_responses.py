import base64
from unittest.mock import MagicMock, patch

import pytest
import requests
import urllib3

from hear.utils.audio_fingerprinter import exception
from hear.utils.audio_fingerprinter.utils import SERVICE_ERROR_CODE_PREFIXE, post_fingerprint_audio


def _post(status_code, body):
    response = MagicMock(status_code=status_code)
    response.json.return_value = body
    with patch("requests.post", return_value=response):
        return post_fingerprint_audio("file.mp3", "title", "user")


def test_ok_response_then_decoded_fingerprint_and_duration():
    body = {"fingerprint": base64.b64encode(b"abc").decode(), "duration": 1.5}
    assert _post(200, body) == (b"abc", 1.5)


@pytest.mark.parametrize(
    "status_code, message, expected",
    [
        (400, f"{SERVICE_ERROR_CODE_PREFIXE}2", exception.WrongFileExtension),
        (400, f"{SERVICE_ERROR_CODE_PREFIXE}3", exception.WrongFileType),
        (400, f"{SERVICE_ERROR_CODE_PREFIXE}4", exception.FileNotInPool),
        (400, f"{SERVICE_ERROR_CODE_PREFIXE}unknown", exception.BadRequestException),
        (400, "no code", exception.BadRequestException),
        (500, "error", exception.InternalServerException),
        (504, "error", TimeoutError),
        (422, f"{SERVICE_ERROR_CODE_PREFIXE}1", exception.FpcalcStatusException),
        (422, "no code", exception.UnprocessableEntityException),
        (404, "error", exception.ServiceNotFoundException),
        (418, "error", exception.AudioFingerprinterException),
    ],
)
def test_error_response_then_mapped_exception(status_code, message, expected):
    with pytest.raises(expected) as raised:
        _post(status_code, {"message": message})
    assert type(raised.value) is expected


@pytest.mark.parametrize(
    "error, expected",
    [
        (requests.exceptions.ConnectionError("Errno 61"), exception.ServiceNotFoundException),
        (requests.exceptions.ConnectionError("Errno 111"), exception.ServiceNotFoundException),
        (requests.exceptions.ConnectionError("reset"), ConnectionError),
        (urllib3.exceptions.MaxRetryError(None, "url"), exception.ServiceNotFoundException),
    ],
)
def test_transport_error_then_mapped_exception(error, expected):
    with patch("requests.post", side_effect=error), pytest.raises(expected):
        post_fingerprint_audio("file.mp3", "title", "user")
