import pytest

from cse.config import Settings
from cse.connectors.mock import MockConnector
from cse.long_context import LongContext, render_corpus
from cse.remote.http import validate_query
from cse.scope import ScopedConnector, parse_sources
from cse.types import Record, Source
from tests.test_sql_agent import Chat


def test_scope_lists_and_searches_only_picked_sources():
    scoped = ScopedConnector(MockConnector(), ["tickets"])
    assert [s.name for s in scoped.sources()] == ["tickets"]
    assert scoped.search("docs", "timeout", 4) == []
    assert all(r.source == "tickets" for r in scoped.search("tickets", "timeout", 4))


def test_long_context_reads_only_picked_sources():
    full = render_corpus(MockConnector())
    observed = {}
    scoped = render_corpus(ScopedConnector(MockConnector(), ["docs"]), observed)
    assert len(scoped) < len(full)
    assert observed and all(r.source == "docs" for r in observed.values())


def test_long_context_fits_once_scoped_and_says_how_to_fix_when_not(tmp_path):
    llm = Chat("Insufficient evidence")
    s = Settings(trace_dir=tmp_path)
    s.long_context_max_tokens = len(render_corpus(ScopedConnector(MockConnector(), ["docs"]))) // 4 + 1
    res, _ = LongContext(MockConnector(), llm, s).run("anything")
    assert res.action == "withheld" and "Answer from" in res.answer and llm.messages == []
    LongContext(ScopedConnector(MockConnector(), ["docs"]), llm, s).run("anything")
    assert len(llm.messages) == 1


class _WithMcp(MockConnector):
    def sources(self):
        return super().sources() + [Source(name="github", description="code", record_types=["mcp"])]

    def search(self, source, query, k):
        if source == "github":
            return [Record(id="GH-github-1", source="github", text="OAuth lives in cse/auth.py", kind="mcp")]
        return super().search(source, query, k)


def test_long_context_fetches_picked_sources_without_a_table():
    observed = {}
    scoped = ScopedConnector(_WithMcp(), ["github"])
    corpus = render_corpus(scoped, observed)
    extra = scoped.extra_records("oauth")
    assert corpus == "" and [r.id for r in extra] == ["GH-github-1"]


@pytest.mark.parametrize("value", ["docs", [1], ["x" * 101], ["s"] * 51])
def test_invalid_sources_are_rejected(value):
    with pytest.raises(ValueError):
        parse_sources(value)


def test_query_carries_sources():
    assert validate_query({"question": "q", "sources": ["docs", "docs", "github"]})["sources"] == ["docs", "github"]
    assert validate_query({"question": "q"})["sources"] is None
    assert validate_query({"question": "q", "sources": []})["sources"] is None


def test_long_context_reads_every_uploaded_part(tmp_path):
    from cse.uploads import UploadStore, UploadsConnector
    store = UploadStore(tmp_path / "uploads.db")
    store.add("notes.txt", ("Part one about Orion. " * 200 + "\n\n" + "Part two about Atlas. " * 200).encode())
    scoped = ScopedConnector(UploadsConnector(MockConnector(), store), ["uploads"])
    extra = scoped.extra_records("anything at all")
    assert len(extra) == len(store.records) > 1
    observed = {}
    render_corpus(scoped, observed)
    assert observed and all(r.source == "uploads" for r in observed.values())  # no dataset records picked


def test_clarifying_question_names_files_not_their_contents():
    from cse.clarification import clarifying_question
    readmes = [Record(id=f"GH-github-{i}", source="github", kind="mcp", text=f"{path}\n# Title\n├── app/ # Backend folder")
               for i, path in enumerate(["PlacementMNIT/README.md", "internship-portal/README.md"])]
    question = clarifying_question(readmes, "what does the readme file say")
    assert question == "Which do you mean: PlacementMNIT/README.md, or internship-portal/README.md?"


def test_long_context_sends_most_related_records_when_everything_is_too_big(tmp_path):
    from cse.long_context import fit_records
    full = len(render_corpus(MockConnector())) // 4
    s = Settings(trace_dir=tmp_path)
    s.long_context_max_tokens = full // 3
    fit = fit_records(MockConnector(), "Orion timeout", s.long_context_max_tokens)
    assert fit and sum(len(r.render()) // 4 + 1 for r in fit) <= s.long_context_max_tokens
    llm = Chat("Insufficient evidence")
    res, trace = LongContext(MockConnector(), llm, s).run("Orion timeout")
    assert len(llm.messages) == 1 and "most related" in res.explanation
    assert trace.of_type("context_fit")[0]["records"] == len(fit)


def test_outdated_ids_stay_readable_but_are_not_cited():
    from cse.llm import normalize_citations, parse_citations
    text = "Current is 45 s [T-00001]. Older records are [D-0001] (10 s) and [M-00001, T-00001]."
    named = {"D-0001", "M-00001"}
    assert normalize_citations(text, {"T-00001"}, named) == "Current is 45 s [T-00001]. Older records are D-0001 (10 s) and M-00001 [T-00001]."
    assert normalize_citations("Made up [X-999] here [T-00001]", {"T-00001"}, named) == "Made up  here [T-00001]"
    assert parse_citations(text, {"T-00001"}) == ["T-00001"]
