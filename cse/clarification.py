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
        else:
            label = fields.get('title') or fields.get('text') or fields.get('body') or record.text
            label = _ID.sub('', label)
            label = re.sub(r'\b\w+_?id:\s*;?', '', label)
            label = re.sub(r'\s+', ' ', label).strip(' ;,')[:140]
        if label and label not in labels:
            labels.append(label)
    return labels


def clarifying_question(records):
    labels = record_readings(records)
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
