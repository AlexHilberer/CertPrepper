from exams.store.records import full_payload


def panel_data(panel):
    return {"id": panel.id, "kind": panel.kind, "title": panel.title, "html": panel.html, "markdown": panel.markdown}


def question_data(question, exam, panels_by_id, permissions):
    panel = panels_by_id.get(question.panel_id)
    area = next((area for area in exam.areas if area["id"] == question.area_id), None)
    can_maintain = permissions.can_maintain(exam.slug)
    sees_people = can_maintain or bool(question.created_by) and question.created_by == permissions.user.username
    return {
        "id": question.id,
        "version": getattr(question, "version", ""),
        "number": question.number,
        "type": question.type,
        "status": question.status,
        "area": area["name"] if area else None,
        "area_id": area["id"] if area else None,
        "stem": question.stem,
        "explanation": question.explanation,
        "answer_text": question.answer_text,
        "retired": question.retired,
        "retired_reason": question.retired_reason or None,
        "payload": full_payload(question.payload),
        "flags": question.flags,
        "panel": panel_data(panel) if panel else None,
        "created_by": question.created_by or None if sees_people else None,
        "verified_by": question.verified_by or None if sees_people else None,
        "verified_at": question.verified_at or None,
        "can_edit": permissions.can_edit_question(question),
        "can_delete": can_maintain,
        "can_verify": can_maintain,
        **(
            {"source_pages": question.source_pages, "source_file": question.source_file}
            if can_maintain and question.source_pages
            else {}
        ),
        **(
            {"previous": {**question.previous, "payload": full_payload(question.previous.get("payload") or {})}}
            if can_maintain and question.previous
            else {}
        ),
    }


STEM_EXCERPT = 200


def question_summary(question, exam, permissions):
    """The few fields a list row needs; the whole question comes from the question endpoint when it is opened."""
    area = next((area["name"] for area in exam.areas if area["id"] == question.area_id), None)
    can_maintain = permissions.can_maintain(exam.slug)
    return {
        "id": question.id,
        "version": getattr(question, "version", ""),
        "number": question.number,
        "type": question.type,
        "status": question.status,
        "area": area,
        "stem": question.stem[:STEM_EXCERPT],
        "retired": question.retired,
        "has_previous": bool(can_maintain and question.previous),
        "can_verify": can_maintain,
    }
