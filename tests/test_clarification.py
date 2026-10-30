from cse.clarification import clarifying_question
from cse.types import Record


def _person(pid, name, role, team):
    return Record(id=pid, source="people", text=f"name: {name}; role: {role}; team: {team}")


def test_options_only_match_the_question():
    recs = [_person("P-1", "Priya Sharma", "Lead Engineer", "Platform"),
            _person("P-9", "Aisha Chen", "Engineering Manager", "Security"),
            _person("P-2", "Priya Sharma", "Senior Engineer", "Analytics")]
    q = clarifying_question(recs, "What did Priya work on?")
    assert "Aisha" not in q
    assert "Platform" in q and "Analytics" in q


def test_falls_back_to_all_records_when_nothing_matches():
    recs = [_person("P-1", "Priya Sharma", "Lead Engineer", "Platform")]
    assert "Priya" in clarifying_question(recs, "What is the status of it?")
