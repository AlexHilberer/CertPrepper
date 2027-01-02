import subprocess

import pytest
from app import pdf
from app.pdf import RenderError, error_summary, render_pdf


def test_the_last_lines_of_the_renderer_output_name_the_failure():
    assert error_summary("one\n\ntwo\nthree\nfour\n") == "two | three | four"
    assert error_summary("") == "The renderer stopped without a message."


def test_long_summaries_are_cut():
    assert len(error_summary("x" * 2000)) == 600


def test_a_failed_run_says_why(tmp_path, monkeypatch):
    result = subprocess.CompletedProcess([], 1, stdout="", stderr="Traceback\nValueError: bad css\n")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    with pytest.raises(RenderError, match=r"could not be typeset: Traceback \| ValueError: bad css"):
        render_pdf("<p>x</p>", tmp_path)


def test_a_killed_renderer_is_reported_as_out_of_memory(tmp_path, monkeypatch):
    result = subprocess.CompletedProcess([], -9, stdout="", stderr="")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    with pytest.raises(RenderError, match="ran out of memory"):
        render_pdf("<p>x</p>", tmp_path)


def test_a_timeout_is_named(tmp_path, monkeypatch):
    def too_slow(*args, **kwargs):
        raise subprocess.TimeoutExpired(args, 900)

    monkeypatch.setattr(subprocess, "run", too_slow)
    with pytest.raises(RenderError, match="longer than 15 minutes"):
        render_pdf("<p>x</p>", tmp_path)


def test_the_renderer_does_not_load_files_outside_its_folder_or_from_the_network(tmp_path):
    from app.weasy import only_workdir_files

    fetch = only_workdir_files(tmp_path)
    for url in ("http://example.org/x.png", "file:///etc/passwd", f"file://{tmp_path}/../outside.png"):
        with pytest.raises(ValueError):
            fetch(url)


def test_subprocesses_do_not_receive_secrets(monkeypatch):
    monkeypatch.setenv("EXPORT_SERVICE_TOKEN", "secret")
    monkeypatch.setenv("AZURE_CLIENT_ID", "identity")
    environment = pdf.tool_environment(LANG="C")
    assert "EXPORT_SERVICE_TOKEN" not in environment and "AZURE_CLIENT_ID" not in environment
    assert environment["LANG"] == "C" and "PATH" in environment


def test_layout_runs_with_the_lowest_priority(monkeypatch, tmp_path):
    seen = {}

    def fake(args, **kwargs):
        seen["args"] = args
        (tmp_path / "export.pdf").write_bytes(b"%PDF")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake)
    render_pdf("<p>x</p>", tmp_path)
    assert seen["args"][-3:-1] == ["-m", "app.weasy"]
    assert "nice" in seen["args"] and "19" in seen["args"]
