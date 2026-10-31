"""Short, readable ambiguity options from evidence, with citation ids kept separate."""
import re

_ID = re.compile(r'\[?\b[A-Z]{1,4}-\d+\b\]?')


def record_readings(records):
    labels = []
    for record in records:
        fields = dict(re.findall(r'(?:^|; )([\w/]+): ([^;]+)', record.text))
        if record.source == 'people' and all(k in fields for k in ('name', 'role', 'team')):
            label = f"{fields['name']}, the {fields['role']} on {fields['team']}"
        elif record.source == 'projects' and 'name' in fields:
            label = f"{fields['name']} ({fields.get('status', 'status unknown')})"
        elif record.kind == 'mcp':
            # Repository and drive rows start with their path or title; the body is not a label.
            label = record.text.strip().split('\n', 1)[0].strip()[:140]
        else:
            label = fields.get('title') or fields.get('text') or fields.get('body') or record.text
            label = _ID.sub('', label)
            label = re.sub(r'\b\w+_?id:\s*;?', '', label)
            label = re.sub(r'\s+', ' ', label).strip(' ;,')[:140]
        if label and label not in labels:
            labels.append(label)
    return labels


_GENERIC = {"what", "who", "which", "did", "does", "work", "worked", "status", "current", "the", "is", "it", "on", "of"}


def _matching(records, question):
    """Records whose name or title shares a word with the question; all records if none do."""
    words = {w for w in re.findall(r"[a-z0-9]+", question.lower()) if w not in _GENERIC and len(w) > 2}
    if not words:
        return records
    hits = [r for r in records if words & set(re.findall(r"[a-z0-9]+", (record_readings([r]) or [""])[0].lower()))]
    return hits or records


def clarifying_question(records, question=""):
    labels = record_readings(_matching(records, question) if question else records)
    if not labels:
        return 'Could you specify which person, project, or topic you mean?'
    return 'Which do you mean: ' + ', or '.join(labels[:6]) + '?'


def readable_text(text, records):
    def replace(match):
        identifier = match.group().strip('[]')
        if identifier in records:
            labels = record_readings([records[identifier]])
            if labels:
                return labels[0]
        return 'another record'
    return _ID.sub(replace, text)
