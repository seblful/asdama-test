"""End-to-end tests for the CLI."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from asdama_test import __version__, cli
from asdama_test.cli import app
from asdama_test.dataset import DataLayout
from asdama_test.split import Split
from asdama_test.vision import PhotoEncoder
from tests.fakes import ColorEmbedder, make_card, make_review, palette, write_dataset

runner = CliRunner()


@pytest.fixture
def layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> DataLayout:
    """Write a tiny dataset, point the CLI at it and swap in a fake encoder."""
    cards = [make_card(nm, imt_id=nm % 3) for nm in range(1, 13)]
    reviews = [
        make_review(f"r{nm}-{i}", nm, nm % 3) for nm in range(1, 7) for i in range(2)
    ]
    layout = write_dataset(
        tmp_path / "data",
        cards,
        reviews,
        dict(zip(range(1, 13), palette(12), strict=True)),
    )
    monkeypatch.setenv("ASDAMA_TEST_DATA__DIR", str(layout.root))
    monkeypatch.setattr(
        cli, "_encoder", lambda _settings: PhotoEncoder(ColorEmbedder(), None)
    )
    return layout


def test_settings_command_prints_the_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`settings` prints the defaults as JSON and leaves the working dir untouched."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["settings"])

    assert result.exit_code == 0, result.output
    printed = json.loads(result.stdout)
    assert printed.keys() == {"logging", "data", "model", "match"}
    assert printed["logging"] == {"format": "text", "level": "INFO"}
    assert list(tmp_path.iterdir()) == []


def test_version_flag_works_without_a_subcommand() -> None:
    """`--version` does not trip over no_args_is_help or "Missing command"."""
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert __version__ in result.output


def test_bare_invocation_shows_help() -> None:
    """No arguments prints help rather than failing."""
    result = runner.invoke(app, [])

    assert "Usage:" in result.output


def test_module_is_executable(tmp_path: Path) -> None:
    """`python -m asdama_test` is a working entry point."""
    result = subprocess.run(
        [sys.executable, "-m", "asdama_test", "--version"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert __version__ in result.stdout


def test_settings_command_reads_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`settings` prints what the environment selects and logs in that format."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "json")
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__LEVEL", "DEBUG")

    result = runner.invoke(app, ["settings"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stderr)["event"] == "showing settings"
    assert json.loads(result.stdout)["logging"] == {"format": "json", "level": "DEBUG"}


@pytest.mark.parametrize("args", [["--version"], ["settings", "--help"]])
def test_version_and_help_do_not_load_settings(
    args: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Invalid configuration cannot break `--version` or a subcommand's `--help`."""
    monkeypatch.setenv("ASDAMA_TEST_LOGGING__FORMAT", "invalid")

    result = runner.invoke(app, args)

    assert result.exit_code == 0, result.output


def test_pipeline_runs_end_to_end(
    layout: DataLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """split, build-index, search and evaluate work together on a tiny dataset."""
    assert runner.invoke(app, ["split", "--base-size", "6"]).exit_code == 0
    assert runner.invoke(app, ["build-index"]).exit_code == 0
    queries = Split.load(layout.split).queries
    known = next(layout.root / q.photo for q in queries if q.in_base)
    known_card = next(q.nm_id for q in queries if q.in_base)
    other = next(layout.root / q.photo for q in queries if not q.in_base)
    answers = runner.invoke(app, ["search", str(known), str(other)])
    evaluated = runner.invoke(app, ["evaluate"])
    monkeypatch.setenv("ASDAMA_TEST_MATCH__ACCEPT", "4")
    rejected = runner.invoke(app, ["search", str(known)])

    assert answers.exit_code == 0, answers.output
    assert answers.stdout.count("Артикул:") >= 2  # one answer per photo
    assert "Товар найден" in answers.stdout
    assert f"Артикул: {known_card}" in answers.stdout
    assert (
        f"https://www.wildberries.ru/catalog/{known_card}/detail.aspx" in answers.stdout
    )
    assert "Товар не найден в тестовой базе" in rejected.stdout
    assert evaluated.exit_code == 0, evaluated.output
    assert json.loads((layout.root / "evaluation.json").read_text())["test (tuned)"]
    answers = (layout.root / "evaluation.csv").read_text(encoding="utf-8").splitlines()
    assert answers[0].startswith("photo,nm_id,in_base")
    assert len(answers) == 1 + len(Split.load(layout.split).part("test"))


def test_cross_validate_reports_every_split(layout: DataLayout) -> None:
    """cross-validate prints each split and saves them with their mean and spread."""
    result = runner.invoke(app, ["cross-validate", "--seeds", "2", "--base-size", "6"])

    assert result.exit_code == 0, result.output
    assert "Тестовые части случайных разбиений" in result.stdout
    path = layout.root / "cross_validation" / "fake--color.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [s["seed"] for s in saved["splits"]] == [0, 1]
    assert saved["test_mean"]["top1"] == 1
    assert not layout.split.exists()  # the saved split is left alone
