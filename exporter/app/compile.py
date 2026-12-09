import logging
import os
import re
import subprocess

LOG = logging.getLogger(__name__)
RUNS = 2
TIMEOUT_SECONDS = 900
# Writes stay inside the working directory and shell escape is off; reads cannot be restricted
# because luaotfload loads its font cache by absolute path, and content never reaches TeX unescaped.
PASSED_VARIABLES = (
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "TEXMF",
    "XDG_",
    "FONTCONFIG",
    "OSFONTDIR",
    "SOURCE_DATE_EPOCH",
)


def tool_environment(**extra):
    """Only what the TeX and pandoc tools need, so the service token and the host credentials never reach them."""
    passed = {name: value for name, value in os.environ.items() if name.startswith(PASSED_VARIABLES)}
    return {**passed, **extra}


class CompileError(Exception):
    pass


def error_summary(log, limit=600):
    """The first LaTeX error with the line it happened on, or the end of the log when there is no `!` line."""
    lines = log.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("!"):
            where = next((text for text in lines[index + 1 : index + 8] if re.match(r"l\.\d+", text)), "")
            return " ".join(part.strip() for part in (line, where) if part)[:limit]
    tail = [line.strip() for line in lines if line.strip()][-3:]
    return " | ".join(tail)[:limit] or "LaTeX stopped without a message."


def compile_pdf(latex, workdir):
    """Typeset the document twice (for page references) and return the PDF bytes."""
    (workdir / "export.tex").write_text(latex, encoding="utf-8")
    command = ["lualatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "export.tex"]
    for run in range(RUNS):
        # The first run only collects page references, so it can skip writing the PDF.
        flags = ["-draftmode"] if run < RUNS - 1 else []
        try:
            result = subprocess.run(
                command[:1] + flags + command[1:],
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SECONDS,
                env=tool_environment(openout_any="p"),
            )
        except subprocess.TimeoutExpired as error:
            raise CompileError(f"Typesetting took longer than {TIMEOUT_SECONDS // 60} minutes.") from error
        if result.returncode != 0:
            LOG.error("lualatex failed:\n%s", result.stdout[-4000:])
            raise CompileError(f"The PDF could not be typeset: {error_summary(result.stdout)}")
    return (workdir / "export.pdf").read_bytes()
