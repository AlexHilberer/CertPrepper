"""Child process of `pdf.render_pdf`: turns `<workdir>/export.html` into `<workdir>/export.pdf`."""

import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

from weasyprint import HTML, default_url_fetcher


def only_workdir_files(workdir):
    """Fetches nothing from the network and no file outside the working directory."""
    root = workdir.resolve()

    def fetch(url, *args, **kwargs):
        path = Path(unquote(urlparse(url).path)).resolve() if url.startswith("file:") else None
        if path is None or root not in path.parents:
            raise ValueError(f"Refused to load {url[:80]}")
        return default_url_fetcher(url, *args, **kwargs)

    return fetch


def prefer_to_be_killed():
    """With no memory limit, the kernel stops this layout run first when memory runs out, not a service."""
    try:
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass


def main(folder):
    prefer_to_be_killed()
    workdir = Path(folder)
    document = HTML(
        filename=workdir / "export.html", base_url=f"{workdir.resolve()}/", url_fetcher=only_workdir_files(workdir)
    )
    document.write_pdf(workdir / "export.pdf")


if __name__ == "__main__":
    main(sys.argv[1])
