"""
The Google Drive folder is found from two parts: this computer's Drive folder (from .env)
and the project's folder inside it (the same on every computer, in paths.py).

These break quietly in the worst way: a wrong path that gets created instead of refused
would put the data in a folder that never syncs to the other computers. Every test uses
made-up folders under tmp_path; none touches the real Drive.
"""

import pytest

from inseguridad_en_mexico import paths


@pytest.fixture
def fake_drive(tmp_path, monkeypatch):
    """A made-up "My Drive" folder, set as this computer's GOOGLE_DRIVE_ROOT."""
    drive = tmp_path / "My Drive"
    drive.mkdir()
    monkeypatch.setenv(paths.DRIVE_ROOT_SETTING, str(drive))
    return drive


def test_the_envipe_folder_is_the_computer_part_plus_the_shared_part(fake_drive):
    expected = fake_drive / paths.DRIVE_PROJECT_FOLDER / paths.ENVIPE_FOLDER
    expected.mkdir(parents=True)
    assert paths.envipe_dir() == expected


@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_missing_drive_setting_stops_with_a_message_naming_it(monkeypatch, value):
    if value is None:
        monkeypatch.delenv(paths.DRIVE_ROOT_SETTING, raising=False)
    else:
        monkeypatch.setenv(paths.DRIVE_ROOT_SETTING, value)
    with pytest.raises(SystemExit) as exit_info:
        paths.drive_root()
    assert paths.DRIVE_ROOT_SETTING in str(exit_info.value)


def test_a_drive_root_that_does_not_exist_stops_with_a_message(tmp_path, monkeypatch):
    """Typically Drive for desktop isn't running, or .env was copied from another computer."""
    missing = tmp_path / "not here" / "My Drive"
    monkeypatch.setenv(paths.DRIVE_ROOT_SETTING, str(missing))
    with pytest.raises(SystemExit) as exit_info:
        paths.drive_root()
    assert str(missing) in str(exit_info.value)


def test_a_missing_project_folder_is_refused_not_created(fake_drive):
    """Creating it would put the data where it doesn't sync; refusing makes the problem visible."""
    with pytest.raises(SystemExit):
        paths.envipe_dir()
    assert not (fake_drive / paths.DRIVE_PROJECT_FOLDER).exists()


def test_an_editions_folder_is_inside_the_envipe_folder(fake_drive):
    expected = fake_drive / paths.DRIVE_PROJECT_FOLDER / paths.ENVIPE_FOLDER / "2026"
    expected.mkdir(parents=True)
    assert paths.envipe_year_dir(2026) == expected


def test_a_missing_editions_folder_is_refused_not_created(fake_drive):
    """A typo in the year must not leave an empty edition folder behind in Drive."""
    envipe = fake_drive / paths.DRIVE_PROJECT_FOLDER / paths.ENVIPE_FOLDER
    envipe.mkdir(parents=True)
    with pytest.raises(SystemExit):
        paths.envipe_year_dir(2027)
    assert not (envipe / "2027").exists()


def test_the_shared_part_holds_nothing_specific_to_one_computer():
    """paths.py is committed to a public repo: the per-computer part (user name, email)
    belongs in .env only."""
    shared = paths.DRIVE_PROJECT_FOLDER / paths.ENVIPE_FOLDER
    assert not shared.is_absolute()
    assert "@" not in str(shared)
