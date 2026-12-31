"""Exercise the rendered document, including the fallback before scripts run."""
from html.parser import HTMLParser
from urllib.parse import unquote

from hermes_cli.session_export import render_session_for_save
from hermes_cli.session_export_html import generate_multi_session_html_export


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.text = []
        self.labels = []
        self.in_label = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
        self.in_label = tag == "span" and dict(attrs).get("class") == "session-id"

    def handle_endtag(self, tag):
        if tag == "span":
            self.in_label = False

    def handle_data(self, data):
        self.text.append(data)
        if self.in_label:
            self.labels.append(data)

    def find(self, tag, css_class=None):
        return [
            attrs for name, attrs in self.elements
            if name == tag and (css_class is None or css_class in attrs.get("class", "").split())
        ]


def test_export_is_readable_offline_without_remote_styles_or_fonts():
    doc = Document(render_session_for_save({
        "id": "one", "messages": [{"role": "user", "content": "Field notes"}],
    }, "html"))
    assert "Field notes" in doc.text
    assert not doc.find("aside")
    assert not [el for _, el in doc.elements if el.get("src")]
    assert not [link for link in doc.find("link") if link.get("href")]
    csp = next(m["content"] for m in doc.find("meta")
               if m.get("http-equiv") == "Content-Security-Policy")
    for script in doc.find("script"):
        assert f"'nonce-{script['nonce']}'" in csp


def test_sidebar_links_address_distinct_views_even_for_incomplete_imports():
    ids = ["日记 / 100% & ?", "alpha", "alpha", None, "", "alpha-2"]
    doc = Document(generate_multi_session_html_export([{"id": value} for value in ids]))
    items = doc.find("a", "session-item")
    views = doc.find("div", "session-view")
    targets = [unquote(el["href"][1:]) for el in items]
    assert len(set(targets)) == len(ids)
    assert targets[0] == ids[0]
    assert targets[-1] == ids[-1]
    assert [label["title"] for label in doc.find("span", "session-id")] == [
        sid or "N/A" for sid in ids
    ]
    assert all(targets)
    assert [el["data-id"] for el in items] == targets
    assert [el["id"] for el in views] == ["view-" + target for target in targets]
    assert [v for v in views if "active" in v["class"].split()] == views[:1]
    assert [link for link in items if link.get("aria-current") == "true"] == items[:1]


def test_searchable_titles_are_not_cut_to_visual_width():
    title = "计划 & " * 40 + "Arrival <notes>"
    doc = Document(generate_multi_session_html_export([{"id": "a", "title": title}, {"id": "b"}]))
    assert doc.text.count(title) == 2  # list item and reader heading
    assert not doc.find("notes")
    assert any(field.get("aria-label") for field in doc.find("input"))
    nav = next(b for b in doc.find("button") if "aria-controls" in b)
    assert nav["aria-controls"] in [el["id"] for el in doc.find("aside")]


def test_disclosures_have_native_keyboard_controls_and_initial_state():
    chat = {"id": "sample", "system_prompt": "Workshop", "messages": [
        {"role": "assistant", "content": "Notes",
         "tool_calls": [{"function": {"name": "format", "arguments": "{}"}}]},
    ]}
    doc = Document(render_session_for_save(chat, "html"))
    assert doc.find("button", "message-header")[0]["aria-expanded"] == "true"
    assert doc.find("button", "system-prompt-header")[0]["aria-expanded"] == "true"
    assert doc.find("button", "tool-call-header")[0]["aria-expanded"] == "false"


def test_similar_prefixes_have_distinct_labels_and_full_ids():
    ids = ["field-notes-2026-12-31-A", "field-notes-2026-12-31-B"]
    doc = Document(generate_multi_session_html_export([{"id": sid} for sid in ids]))
    labels = doc.find("span", "session-id")
    assert [label["title"] for label in labels] == ids
    assert len(set(doc.labels)) == len(ids)
