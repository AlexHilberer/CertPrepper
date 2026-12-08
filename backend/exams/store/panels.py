from exams.store.backend import Where
from exams.store.clients import table
from exams.store.documents import decode
from exams.store.records import Panel
from exams.store.tables import delete_partition, delete_row, get_record, list_records, query_by_rows, save_record

PANELS = "panels"
PANEL_COLUMNS = ("kind", "title", "ref")


def list_panels(exam_slug):
    return list_records(PANELS, exam_slug, Panel)


def list_panel_summaries(exam_slug):
    """Panels without their texts (id, kind, title, ref); rows stored before the light columns existed
    are read in full.
    """
    rows = table(PANELS).query(Where(partition=exam_slug), select=["RowKey", *PANEL_COLUMNS])
    return [
        Panel(exam=exam_slug, id=row["RowKey"], kind=row["kind"], ref=row["ref"], title=row["title"])
        if "title" in row
        else get_panel(exam_slug, row["RowKey"])
        for row in rows
    ]


def get_panels(exam_slug, panel_ids):
    panels = (Panel.from_dict(decode(row)) for row in query_by_rows(PANELS, exam_slug, sorted(panel_ids)))
    return {panel.id: panel for panel in panels}


def get_panel(exam_slug, panel_id):
    return get_record(PANELS, exam_slug, panel_id, Panel)


def delete_panel(exam_slug, panel_id):
    delete_row(PANELS, exam_slug, panel_id)


def save_panel(panel):
    columns = {name: getattr(panel, name) for name in PANEL_COLUMNS}
    save_record(PANELS, panel.exam, panel.id, panel, columns)


def delete_panels(exam_slug):
    delete_partition(PANELS, exam_slug)
