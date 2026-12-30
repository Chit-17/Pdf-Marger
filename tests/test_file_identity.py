
from utils.file_identity import (
    normalize_file_path,
    remove_duplicate_paths,
    find_duplicate_paths,
)


def test_normalize_file_path(tmp_path):
    path = tmp_path / "sample.pdf"

    normalized = normalize_file_path(path)

    assert normalized


def test_remove_duplicate_paths(tmp_path):
    path = tmp_path / "sample.pdf"

    paths = [
        str(path),
        str(path),
        str(path),
    ]

    result = remove_duplicate_paths(paths)

    assert len(result) == 1


def test_preserve_order_when_removing_duplicates(tmp_path):
    first = tmp_path / "first.pdf"
    second = tmp_path / "second.pdf"

    paths = [
        str(first),
        str(second),
        str(first),
    ]

    result = remove_duplicate_paths(paths)

    assert len(result) == 2
    assert result[0] == str(first.resolve())
    assert result[1] == str(second.resolve())


def test_find_duplicate_paths(tmp_path):
    path = tmp_path / "duplicate.pdf"

    paths = [
        str(path),
        str(path),
    ]

    duplicates = find_duplicate_paths(paths)

    assert len(duplicates) == 1


def test_duplicate_detection_handles_relative_paths(tmp_path, monkeypatch):
    path = tmp_path / "relative.pdf"
    path.touch()

    monkeypatch.chdir(tmp_path)

    paths = [
        "relative.pdf",
        str(tmp_path / "." / "relative.pdf"),
        str(path),
    ]

    duplicates = find_duplicate_paths(paths)

    assert len(duplicates) == 2


def test_remove_duplicates_returns_resolved_paths(tmp_path, monkeypatch):
    path = tmp_path / "resolved.pdf"
    path.touch()

    monkeypatch.chdir(tmp_path)

    result = remove_duplicate_paths(
        ["resolved.pdf", str(path)]
    )

    assert result == [str(path.resolve())]


def test_empty_input_is_supported():
    assert remove_duplicate_paths([]) == []
    assert find_duplicate_paths([]) == []


def test_same_content_different_files_are_not_path_duplicates(
    tmp_path,
):
    first = tmp_path / "same_one.pdf"
    second = tmp_path / "same_two.pdf"

    first.write_bytes(b"identical")
    second.write_bytes(b"identical")

    assert remove_duplicate_paths(
        [str(first), str(second)]
    ) == [str(first.resolve()), str(second.resolve())]
