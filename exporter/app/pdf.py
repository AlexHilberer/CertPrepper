import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

LOG = logging.getLogger(__name__)
TIMEOUT_SECONDS = 900
# The renderer only needs the system and font settings, so the service token and the host credentials never reach it.
PASSED_VARIABLES = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "XDG_", "FONTCONFIG", "SOURCE_DATE_EPOCH")


def tool_environment(**extra):
    passed = {name: value for name, value in os.environ.items() if name.startswith(PASSED_VARIABLES)}
    return {**passed, **extra}


def low_priority():
    """Lowest CPU and disk priority, so a long layout run never slows down the other services on the host."""
    command = []
    if shutil.which("nice"):
        command += ["nice", "-n", "19"]
    if shutil.which("ionice"):
        command += ["ionice", "-c", "3"]
    return command


class RenderError(Exception):
    pass


def error_summary(output, limit=600):
    """The last lines the renderer wrote, which name the failure."""
    tail = [line.strip() for line in output.splitlines() if line.strip()][-3:]
    return " | ".join(tail)[:limit] or "The renderer stopped without a message."


def render_pdf(html, workdir):
    """Lay out the document with WeasyPrint in a child process (own time limit, no secrets) and return the PDF bytes."""
    workdir = Path(workdir)
    (workdir / "export.html").write_text(html, encoding="utf-8")
    try:
        result = subprocess.run(
            [*low_priority(), sys.executable, "-m", "app.weasy", str(workdir)],
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            env=tool_environment(),
        )
    except subprocess.TimeoutExpired as error:
        raise RenderError(f"Typesetting took longer than {TIMEOUT_SECONDS // 60} minutes.") from error
    if result.returncode != 0:
        LOG.error("The renderer failed:\n%s", result.stderr[-4000:])
        reason = "ran out of memory" if result.returncode == -9 else error_summary(result.stderr)
        raise RenderError(f"The PDF could not be typeset: {reason}")
    return (workdir / "export.pdf").read_bytes()
