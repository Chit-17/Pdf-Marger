
import os
from pathlib import Path


def normalize_file_path(file_path: str | Path) -> str:
    """
    Return a normalized absolute path for file comparison.
    """

    return os.path.normcase(
        os.path.abspath(
            os.path.expanduser(str(file_path))
        )
    )


def remove_duplicate_paths(file_paths: list[str]) -> list[str]:
    """
    Remove duplicate file paths while preserving their order.
    """

    unique_paths = []
    seen_paths = set()

    for file_path in file_paths:
        normalized = normalize_file_path(file_path)

        if normalized not in seen_paths:
            seen_paths.add(normalized)
            unique_paths.append(str(Path(file_path).resolve()))

    return unique_paths


def find_duplicate_paths(file_paths: list[str]) -> list[str]:
    """
    Return duplicate paths found in the input.
    """

    seen_paths = set()
    duplicates = []

    for file_path in file_paths:
        normalized = normalize_file_path(file_path)

        if normalized in seen_paths:
            duplicates.append(file_path)
        else:
            seen_paths.add(normalized)

    return duplicates
