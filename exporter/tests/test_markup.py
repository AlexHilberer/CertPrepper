from app.markup import to_html


def test_fragments_are_converted_and_keyed_like_the_input():
    result = to_html({"a": "**bold**", ("b", 1): "*italic*", "empty": ""}, "markdown")
    assert result["a"] == "<p><strong>bold</strong></p>"
    assert result[("b", 1)] == "<p><em>italic</em></p>" and result["empty"] == ""


def test_scripts_handlers_and_foreign_markup_are_removed():
    result = to_html(
        {"x": "<script>alert(1)</script>hi <b onclick=\"x()\">bold</b> <iframe src='http://evil.example'></iframe>"},
        "markdown",
    )["x"]
    assert "script" not in result and "onclick" not in result and "iframe" not in result and "<b>bold</b>" in result


def test_images_point_to_downloaded_files_or_are_dropped():
    result = to_html(
        {"ok": "![s](/media/a.png)", "gone": "![s](/media/b.png)", "remote": "![x](https://evil.example/x.png)"},
        "markdown",
        {"/media/a.png": "img/0000.png"},
    )
    assert 'src="img/0000.png"' in result["ok"]
    assert "image not available" in result["gone"] and "image not available" in result["remote"]
    assert "evil.example" not in result["remote"]


def test_images_in_other_spellings_are_localized_or_dropped():
    images = {"/media/a.png": "img/0000.png"}
    markdown = to_html(
        {"titled": "![a](/media/a.png 'title')", "remote": "![a](/etc/passwd 'title')", "dq": '![a](/media/a.png "t")'},
        "markdown",
        images,
    )
    assert 'src="img/0000.png"' in markdown["titled"] and 'src="img/0000.png"' in markdown["dq"]
    assert "passwd" not in markdown["remote"] and "image not available" in markdown["remote"]
    html = to_html(
        {"single": "<img src='/media/a.png'>", "evil": "<img src='/etc/passwd'>", "bare": "<img src=/etc/hosts>"},
        "html",
        images,
    )
    assert 'src="img/0000.png"' in html["single"]
    assert all("passwd" not in html[key] and "hosts" not in html[key] for key in ("evil", "bare"))


def test_an_image_naming_a_local_file_directly_is_dropped():
    images = {"/m.png": "img/0000.png"}
    result = to_html({"x": '<img src="img/0001.png"> <img src="/m.png">'}, "html", images)["x"]
    assert "img/0001.png" not in result and 'src="img/0000.png"' in result and "image not available" in result


def test_html_case_studies_keep_headings_and_tables():
    result = to_html({"p": "<h2>Overview</h2><table><tr><th>Site</th></tr><tr><td>Berlin</td></tr></table>"}, "html")["p"]
    assert "<h2>Overview</h2>" in result and "<table>" in result and "Berlin" in result


def test_markdown_tables_become_tables():
    assert "<table>" in to_html({"t": "| a | b |\n|---|---|\n| 1 | 2 |"}, "markdown")["t"]


def test_fenced_code_with_a_language_is_highlighted_and_plain_code_is_not():
    colored = to_html({"c": "```python\nprint('x')\n```"}, "markdown")["c"]
    plain = to_html({"c": "```\nlong code\n```"}, "markdown")["c"]
    assert 'class="highlight"' in colored and '<span class="' in colored
    assert "<pre><code>long code" in plain and "highlight" not in plain


def test_classes_from_content_cannot_pick_the_booklet_styles():
    result = to_html({"x": '<div class="cover question">x</div><span class="k unit">y</span>'}, "html")["x"]
    assert "cover" not in result and "question" not in result and "unit" not in result and 'class="k"' in result


def test_dollar_signs_and_braces_are_plain_text():
    result = to_html({"x": "Use {{$userId}} and $5 here"}, "markdown")["x"]
    assert "{{$userId}}" in result and "$5" in result


def test_underline_tags_become_underlined_text():
    result = to_html({"a": "x <u>under</u> y", "open": "x <u>open", "stray": "x </u> y"}, "markdown")
    assert "<u>under</u>" in result["a"]
    assert result["open"].count("<u>") == result["open"].count("</u>")
    assert "</u>" not in result["stray"]


def test_links_keep_only_safe_schemes():
    result = to_html({"x": "[ok](https://learn.microsoft.com/a) [bad](javascript:alert(1))"}, "markdown")["x"]
    assert 'href="https://learn.microsoft.com/a"' in result and "href=\"javascript" not in result


def test_highlighted_code_has_no_background_patches():
    from app.markup import PYGMENTS_CSS

    assert ".highlight, .highlight span { background: none !important" in PYGMENTS_CSS
