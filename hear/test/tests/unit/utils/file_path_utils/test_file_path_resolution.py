from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.files import File as DjangoFile
from django.core.files.uploadedfile import TemporaryUploadedFile
from django.db.models.fields.files import FieldFile

from hear import settings
from hear.utils.file_path_utils import get_file_name_original, get_file_path


class StubFieldFile(FieldFile):
    file = None
    path = None

    def __init__(self, *, name, file=None, path=None):
        self.name = name
        self.file = file
        self.path = path


class PathlessFieldFile(StubFieldFile):
    @property
    def path(self):
        raise AttributeError("path")

    @path.setter
    def path(self, value):
        pass


@pytest.fixture
def media_root(tmp_path):
    with patch.object(settings, "MEDIA_ROOT", str(tmp_path)):
        yield tmp_path


@pytest.fixture
def existing_file(tmp_path):
    file_path = tmp_path / "track.mp3"
    file_path.write_bytes(b"x")
    return str(file_path)


def test_field_file_wrapping_temporary_upload_then_temporary_path():
    upload = TemporaryUploadedFile("track.mp3", "audio/mpeg", 0, None)
    try:
        assert get_file_path(StubFieldFile(name="track.mp3", file=upload)) == upload.temporary_file_path()
    finally:
        upload.close()


def test_field_file_with_existing_absolute_inner_name_then_inner_name(existing_file):
    field_file = StubFieldFile(name="n", file=SimpleNamespace(name=existing_file))
    assert get_file_path(field_file) == existing_file


@pytest.mark.parametrize("inner", [None, SimpleNamespace(name="relative"), SimpleNamespace()])
def test_field_file_with_existing_absolute_path_then_path(existing_file, inner):
    assert get_file_path(StubFieldFile(name="n", file=inner, path=existing_file)) == existing_file


@pytest.mark.parametrize("inner", [None, SimpleNamespace()])
def test_field_file_with_existing_relative_path_then_media_path(media_root, existing_file, inner):
    assert get_file_path(StubFieldFile(name="n", file=inner, path="track.mp3")) == existing_file


@pytest.mark.parametrize("inner", [None, SimpleNamespace()])
def test_field_file_with_missing_relative_path_then_media_path(media_root, inner):
    result = get_file_path(StubFieldFile(name="n", file=inner, path="absent.mp3"))
    assert result == str(media_root / "absent.mp3")


@pytest.mark.parametrize("inner_name", ["/absent/track.mp3", "relative.mp3"])
def test_pathless_field_file_with_inner_name_then_inner_name(inner_name):
    field_file = PathlessFieldFile(name="n", file=SimpleNamespace(name=inner_name))
    assert get_file_path(field_file) == inner_name


@pytest.mark.parametrize("inner", [None, SimpleNamespace()])
def test_pathless_field_file_without_inner_name_then_name(inner):
    assert get_file_path(PathlessFieldFile(name="n", file=inner)) == "n"


def test_field_file_with_missing_absolute_path_then_name():
    assert get_file_path(StubFieldFile(name="n", path="/absent/track.mp3")) == "n"


def test_field_file_without_name_then_value_error():
    with pytest.raises(ValueError, match="has no name"):
        get_file_path(StubFieldFile(name=None))


def test_django_file_with_existing_inner_file_then_inner_name(existing_file):
    file = DjangoFile(SimpleNamespace(name=existing_file), name="n")
    assert get_file_path(file) == existing_file


@pytest.mark.parametrize("inner", [None, SimpleNamespace(), SimpleNamespace(name="/absent/track.mp3")])
def test_django_file_without_usable_inner_file_then_own_name(inner):
    assert get_file_path(DjangoFile(inner, name="n")) == "n"


def test_django_file_with_existing_absolute_name_then_name(existing_file):
    assert get_file_path(DjangoFile(None, name=existing_file)) == existing_file


def test_unknown_type_then_string_representation():
    assert get_file_path(123) == "123"


def test_original_name_of_string_then_string():
    assert get_file_name_original("track.mp3") == "track.mp3"


def test_original_name_of_unknown_type_then_not_implemented():
    with pytest.raises(NotImplementedError):
        get_file_name_original(123)
