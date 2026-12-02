from exams.core.images import upload_url
from exams.core.tally import count_by
from exams.store.records import PANEL_KINDS, STATUS_UNVERIFIED, STATUS_VERIFIED

NO_CONTEXT = "none"
NO_AREA = "none"


def provider_data(provider, exams):
    return {
        "slug": provider.slug,
        "name": provider.name,
        "website_url": provider.website_url,
        "logo_url": upload_url(provider.logo),
        "levels": provider.levels,
        "exam_count": len(exams),
        "question_count": sum(exam.counts["questions"] for exam in exams),
    }


def exam_summary(exam):
    return {
        "slug": exam.slug,
        "code": exam.code,
        "title": exam.title,
        "question_count": exam.counts["questions"],
        "is_retired": exam.is_retired,
        "level": exam.level,
        "has_panels": exam.counts.get("case_study", 0) + exam.counts.get("scenario", 0) > 0,
    }


def exam_with_provider(exam, provider_name):
    return {**exam_summary(exam), "provider": exam.provider, "provider_name": provider_name}


def area_list(exam, area_counts):
    return [{"id": area["id"], "name": area["name"], "count": area_counts.get(area["id"], 0)} for area in exam.areas]


def exam_filter_list(exams, counts, with_areas=True):
    """The exams that have results, as `{slug, code, count[, areas]}`, ordered by code."""
    return [
        {
            "slug": slug,
            "code": exams[slug].code,
            "count": counts[slug],
            **(
                {"areas": [{"id": area["id"], "name": area["name"]} for area in exams[slug].areas]}
                if with_areas
                else {}
            ),
        }
        for slug in sorted(counts, key=lambda slug: exams[slug].code)
    ]


def exam_detail(exam, provider, provider_exams, rows, panels, permissions, verified_only, own=""):
    scoped = [
        row
        for row in rows
        if not verified_only or row["status"] == STATUS_VERIFIED or (own and row["created_by"] == own)
    ]
    area_counts = count_by(scoped, "area_id")
    areas = area_list(exam, area_counts)
    if area_counts.get(0):
        areas.append({"id": NO_AREA, "name": "", "count": area_counts[0]})
    kind_counts = count_by(scoped, "panel_kind")
    status_counts = count_by(rows, "status")
    return {
        "slug": exam.slug,
        "code": exam.code,
        "title": exam.title,
        "description": exam.description,
        "official_url": exam.official_url,
        "question_count": len(scoped),
        "own_unverified_count": sum(
            row["status"] != STATUS_VERIFIED and row["created_by"] == permissions.user.username for row in rows
        ),
        "retired_count": exam.counts.get("retired", 0),
        "is_retired": exam.is_retired,
        "level": exam.level,
        "version": exam.version,
        "provider": provider_data(provider, provider_exams),
        "areas": areas,
        "contexts": [
            {"kind": kind, "count": kind_counts.get("" if kind == NO_CONTEXT else kind, 0)}
            for kind in [*PANEL_KINDS, NO_CONTEXT]
        ],
        "type_counts": count_by(scoped, "type"),
        "status_counts": {status: status_counts.get(status, 0) for status in (STATUS_VERIFIED, STATUS_UNVERIFIED)},
        "panels": [
            {"id": panel.id, "kind": panel.kind, "title": panel.title}
            for panel in sorted(panels, key=lambda panel: (panel.kind, panel.title))
        ],
        "can_maintain": permissions.can_maintain(exam.slug),
    }
