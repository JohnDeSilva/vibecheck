"""Tests for the SFX categories taxonomy configuration module.

Validates loading, saving, and fallback behaviour for the TOML-based
category taxonomy used during SFX classification review.
"""

from pathlib import Path

from vibecheck.utils.categories import (
    DEFAULT_CATEGORIES,
    get_categories_filepath,
    load_sfx_categories,
    save_sfx_categories,
)

# ---------------------------------------------------------------------------
# DEFAULT_CATEGORIES structure
# ---------------------------------------------------------------------------


def test_default_categories_has_expected_structure() -> None:
    """DEFAULT_CATEGORIES is a non-empty dict mapping str to list[str]."""
    assert isinstance(DEFAULT_CATEGORIES, dict)
    assert len(DEFAULT_CATEGORIES) > 0

    for category_name, subcategories in DEFAULT_CATEGORIES.items():
        assert isinstance(category_name, str), f"Category key is not str: {category_name!r}"
        assert isinstance(subcategories, list), f"Subcategories for {category_name!r} is not a list"
        assert len(subcategories) > 0, f"Category {category_name!r} has no subcategories"
        for subcategory in subcategories:
            assert isinstance(subcategory, str), (
                f"Subcategory in {category_name!r} is not str: {subcategory!r}"
            )


def test_default_categories_contains_known_categories() -> None:
    """DEFAULT_CATEGORIES includes all expected top-level keys."""
    expected_categories: set[str] = {
        "Ambience",
        "Footsteps",
        "Impact",
        "Whoosh",
        "UI",
        "Foley",
        "Weapons",
        "Vehicle",
        "Human",
        "Machine",
    }
    assert set(DEFAULT_CATEGORIES.keys()) == expected_categories


# ---------------------------------------------------------------------------
# get_categories_filepath
# ---------------------------------------------------------------------------


def test_get_categories_filepath_returns_library_path_when_lib_root_set(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """When a library root is set, path is inside the library's .config/."""
    library_root = Path("/tmp/test_library")

    mocker.patch("vibecheck.session.get_library_root", return_value=library_root)

    result: Path = get_categories_filepath()
    assert result == library_root / ".config" / "sfx_categories.toml"


def test_get_categories_filepath_returns_app_data_path_when_no_lib_root(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """When no library root is set, path falls back to the app data directory."""
    mocker.patch("vibecheck.session.get_library_root", return_value=None)

    app_data_dir = Path("/tmp/app_data")
    mocker.patch(
        "vibecheck.utils.categories.get_app_data_directory",
        return_value=app_data_dir,
    )

    result: Path = get_categories_filepath()
    assert result == app_data_dir / "sfx_categories.toml"


# ---------------------------------------------------------------------------
# load_sfx_categories — file exists, valid TOML
# ---------------------------------------------------------------------------


def test_load_sfx_categories_returns_parsed_categories_when_file_exists(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """load_sfx_categories returns the categories parsed from an existing TOML file."""
    categories_file = tmp_path / "sfx_categories.toml"
    categories_file.write_text(
        '[Ambience]\nsubcategories = ["Indoor", "Outdoor"]\n\n'
        '[Impact]\nsubcategories = ["Hit", "Crash"]\n',
        encoding="utf-8",
    )

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()
    assert result == {
        "Ambience": ["Indoor", "Outdoor"],
        "Impact": ["Hit", "Crash"],
    }


def test_load_sfx_categories_handles_empty_toml_file(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Empty TOML file yields an empty dict (no categories parsed)."""
    categories_file = tmp_path / "sfx_categories.toml"
    categories_file.write_text("", encoding="utf-8")

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()
    assert result == {}


# ---------------------------------------------------------------------------
# load_sfx_categories — file does not exist, creates default
# ---------------------------------------------------------------------------


def test_load_sfx_categories_creates_default_when_file_missing(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """load_sfx_categories creates the default categories file when none exists."""
    categories_file = tmp_path / "sfx_categories.toml"
    assert not categories_file.exists()

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)
    mock_save = mocker.patch("vibecheck.utils.categories.save_sfx_categories", return_value=True)

    result: dict[str, list[str]] = load_sfx_categories()

    mock_save.assert_called_once_with(DEFAULT_CATEGORIES)
    assert result == DEFAULT_CATEGORIES


def test_load_sfx_categories_creates_default_and_writes_toml(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """When the file is missing, load_sfx_categories actually writes the TOML."""
    categories_file = tmp_path / "sfx_categories.toml"
    assert not categories_file.exists()

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()

    assert categories_file.exists()
    content: str = categories_file.read_text(encoding="utf-8")
    assert "[Ambience]" in content
    assert 'subcategories = ["Indoor", "Outdoor", "Nature"' in content
    assert result == DEFAULT_CATEGORIES


# ---------------------------------------------------------------------------
# load_sfx_categories — TOML parse error
# ---------------------------------------------------------------------------


def test_load_sfx_categories_returns_default_on_toml_parse_error(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """load_sfx_categories returns DEFAULT_CATEGORIES when TOML parsing fails."""
    categories_file = tmp_path / "sfx_categories.toml"
    categories_file.write_text("invalid toml [[[", encoding="utf-8")

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()
    assert result == DEFAULT_CATEGORIES


def test_load_sfx_categories_returns_default_on_malformed_entry(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Entries that are not dicts with 'subcategories' are silently skipped."""
    categories_file = tmp_path / "sfx_categories.toml"
    categories_file.write_text(
        '[Valid]\nsubcategories = ["A"]\n\n[Invalid]\nvalue = 42\n',
        encoding="utf-8",
    )

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()
    assert result == {"Valid": ["A"]}


def test_load_sfx_categories_returns_default_on_non_list_subcategories(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Entries whose subcategories value is not a list are skipped."""
    categories_file = tmp_path / "sfx_categories.toml"
    categories_file.write_text(
        '[Test]\nsubcategories = "not a list"\n',
        encoding="utf-8",
    )

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()
    assert result == {}


# ---------------------------------------------------------------------------
# save_sfx_categories — success
# ---------------------------------------------------------------------------


def test_save_sfx_categories_returns_true_on_success(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """save_sfx_categories returns True when writing succeeds."""
    categories_file = tmp_path / "subdir" / "sfx_categories.toml"
    assert not categories_file.parent.exists()

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    categories: dict[str, list[str]] = {"Test": ["A", "B"]}
    result: bool = save_sfx_categories(categories)
    assert result is True


def test_save_sfx_categories_writes_correct_toml_format(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """save_sfx_categories writes valid TOML that can be parsed back."""
    categories_file = tmp_path / "sfx_categories.toml"

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    categories: dict[str, list[str]] = {
        "Ambience": ["Indoor", "Outdoor"],
        "Impact": ["Hit"],
    }
    assert save_sfx_categories(categories) is True

    import tomllib

    with open(categories_file, "rb") as file_handle:
        parsed = tomllib.load(file_handle)

    assert parsed["Ambience"]["subcategories"] == ["Indoor", "Outdoor"]
    assert parsed["Impact"]["subcategories"] == ["Hit"]


def test_save_sfx_categories_creates_parent_directories(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """save_sfx_categories creates parent directories if they do not exist."""
    categories_file = tmp_path / "deep" / "nested" / "sfx_categories.toml"
    assert not categories_file.parent.exists()

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: bool = save_sfx_categories({"Cat": ["Sub"]})
    assert result is True
    assert categories_file.exists()


# ---------------------------------------------------------------------------
# save_sfx_categories — error handling
# ---------------------------------------------------------------------------


def test_save_sfx_categories_returns_false_on_write_error(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
) -> None:
    """save_sfx_categories returns False when writing raises an exception."""
    mock_path = mocker.MagicMock(spec=Path)
    mock_path.parent = mocker.MagicMock(spec=Path)
    mock_path.parent.mkdir = mocker.MagicMock()
    mock_path.write_text = mocker.MagicMock(side_effect=PermissionError("Permission denied"))

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=mock_path)

    result: bool = save_sfx_categories({"Cat": ["Sub"]})
    assert result is False


def test_save_sfx_categories_returns_false_on_permission_error(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """save_sfx_categories returns False when the directory cannot be created."""
    categories_file = tmp_path / "sfx_categories.toml"

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)
    mock_mkdir = mocker.patch.object(Path, "mkdir", side_effect=PermissionError("denied"))

    result: bool = save_sfx_categories({"Cat": ["Sub"]})
    assert result is False
    mock_mkdir.assert_called_once_with(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Integration: round-trip save then load
# ---------------------------------------------------------------------------


def test_save_then_load_round_trip(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """Categories saved to TOML can be loaded back identically."""
    categories_file = tmp_path / "sfx_categories.toml"

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    original: dict[str, list[str]] = {
        "Custom": ["Alpha", "Beta", "Gamma"],
        "Other": ["Only"],
    }

    assert save_sfx_categories(original) is True

    # Re-load from the same file
    loaded: dict[str, list[str]] = load_sfx_categories()
    assert loaded == original


def test_load_with_invalid_toml_does_not_overwrite_default_file(
    mocker: pytest_mock.MockerFixture,  # type: ignore[name-defined]  # noqa: F821
    tmp_path: Path,
) -> None:
    """When the existing file has invalid TOML, the original file is preserved."""
    categories_file = tmp_path / "sfx_categories.toml"
    categories_file.write_text("invalid [[[ toml", encoding="utf-8")

    mocker.patch("vibecheck.utils.categories.get_categories_filepath", return_value=categories_file)

    result: dict[str, list[str]] = load_sfx_categories()
    assert result == DEFAULT_CATEGORIES

    # The original content should remain unchanged
    assert categories_file.read_text(encoding="utf-8") == "invalid [[[ toml"
