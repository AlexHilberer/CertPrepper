"""The pages of a PDF rendered once into a folder, so a run reads them without the import's blob store."""

import os

from exams.imports.pdf import prepare


class Pages:
    def __init__(self, pdf_path, directory, first=1, last=None):
        """The pages first..last of the PDF, numbered from 1 as an import of just that range would number them."""
        last = last or prepare.page_count(pdf_path)
        self.count = last - first + 1
        self.files = {}
        for page in range(1, self.count + 1):
            self.files[page, "txt"] = prepare.page_text(pdf_path, first + page - 1).encode()
            with open(prepare.render_page(pdf_path, first + page - 1, directory), "rb") as handle:
                self.files[page, "jpg"] = handle.read()

    def fetch(self, page, kind):
        data = self.files.get((page, kind))
        return data if data and (kind != "txt" or data.strip()) else None


def render(pdf_path, directory, first=1, last=None):
    os.makedirs(directory, exist_ok=True)
    return Pages(pdf_path, directory, first, last)
