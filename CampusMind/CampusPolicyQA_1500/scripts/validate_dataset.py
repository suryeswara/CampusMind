from pathlib import Path
import json
from collections import Counter
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'

def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

docs = read_jsonl(DATA / 'synthetic_documents.jsonl')
items = read_jsonl(DATA / 'campuspolicyqa_1500.jsonl')
doc_map = {d['document_id']: d for d in docs}
errors = []
if len(items) != 1500: errors.append(f'Expected 1500 records, got {len(items)}')
ids = [x['qa_id'] for x in items]
if len(ids) != len(set(ids)): errors.append('Duplicate qa_id values')
for x in items:
    if not x.get('question') or not x.get('answer', {}).get('text'):
        errors.append(f"Missing question/answer: {x.get('qa_id')}")
    if x['answerability'] == 'answerable' and not x['evidence']:
        errors.append(f"Answerable record has no evidence: {x['qa_id']}")
    for e in x['evidence']:
        d = doc_map.get(e['document_id'])
        if not d:
            errors.append(f"Unknown document in {x['qa_id']}: {e['document_id']}")
            continue
        start, end = e['start_char'], e['end_char']
        if d['text'][start:end] != e['evidence_text']:
            errors.append(f"Evidence offset mismatch: {x['qa_id']} / {e['evidence_id']}")
    if x['split'] not in {'train', 'validation', 'test'}:
        errors.append(f"Invalid split: {x['qa_id']}")

# Check no source document appears in more than one split.
doc_splits = {}
for x in items:
    for e in x['evidence']:
        doc_splits.setdefault(e['document_id'], set()).add(x['split'])
for doc_id, splits in doc_splits.items():
    if len(splits) > 1: errors.append(f'Source leakage: {doc_id} appears in {splits}')

print('Documents:', len(docs))
print('Examples:', len(items))
print('Splits:', dict(Counter(x['split'] for x in items)))
print('Question types:', dict(Counter(x['question_type'] for x in items)))
print('Answerability:', dict(Counter(x['answerability'] for x in items)))
if errors:
    print('\nVALIDATION FAILED')
    for e in errors[:50]: print('-', e)
    raise SystemExit(1)
print('\nVALIDATION PASSED')
