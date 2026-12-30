from app.model import render_template


def test_unknown_double_braces_are_printed_as_escaped_text():
    html = render_template("run: ${{ github.ref }} az {{verb}}", "code", {"verb": 1})
    assert "${{ github.ref }}" in html and 'class="badge badge-blank">1<' in html


def test_a_blank_inside_literal_braces_is_still_a_blank():
    html = render_template("ref: ${{ {{ref}} }}", "code", {"ref": 1})
    assert html.startswith("ref: ${{ ") and html.endswith(" }}") and 'badge-blank">1<' in html


def test_html_in_a_template_is_escaped():
    assert "&lt;b&gt;" in render_template("<b>x</b> {{a}}", "prose", {"a": 1})
