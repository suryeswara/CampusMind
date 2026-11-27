"""Validate CampusPolicyQA-10000: schema, evidence offsets, splits, follow-ups, numeric grounding."""
from pathlib import Path
import json, re
from collections import Counter, defaultdict
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'

def read(p): return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]
docs = read(DATA / 'synthetic_documents.jsonl')
items = read(DATA / 'campuspolicyqa_10000.jsonl')
dm = {d['document_id']: d for d in docs}
byid = {x['qa_id']: x for x in items}
errors = []
def err(m): errors.append(m)

if len(items) != 10000: err(f'Expected 10000 records, got {len(items)}')
if len(byid) != len(items): err('Duplicate qa_id values')
keys = [(x['question'], x['conversation']['history'][0]['content'] if x['conversation']['history'] else '') for x in items]
if len(set(keys)) != len(keys): err('Duplicate question/history pairs')
num = lambda s: set(re.findall(r'\d+(?:\.\d+)?', s.replace(',', '')))
per_doc = Counter()
for x in items:
    q = x['qa_id']
    if not x['question'] or not x['answer']['text']: err(f'Missing question/answer: {q}')
    a = x['answerability']
    if a == 'answerable' and not x['evidence']: err(f'Answerable without evidence: {q}')
    if a != 'answerable' and x['evidence']: err(f'Non-answerable with evidence: {q}')
    if x['split'] not in {'train', 'validation', 'test'}: err(f'Invalid split: {q}')
    ev_nums = set()
    for e in x['evidence']:
        d = dm.get(e['document_id'])
        if not d: err(f'Unknown document {q}'); continue
        per_doc[d['document_id']] += 0
        if d['text'][e['start_char']:e['end_char']] != e['evidence_text']: err(f'Offset mismatch: {q}')
        pg = next(p for p in d['pages'] if p['start_char'] <= e['start_char'] < p['end_char'])
        if pg['page_number'] != e['page_number']: err(f'Page mismatch: {q}')
        ch = next((c for c in d['chunks'] if c['chunk_id'] == e['chunk_id']), None)
        if not ch or not (ch['start_char'] <= e['start_char'] < ch['end_char']): err(f'Chunk mismatch: {q}')
        ev_nums |= num(e['evidence_text'])
    if x['metadata']['reasoning'] in {'lookup', 'threshold', 'comparison'}:
        extra = num(x['answer']['text']) - ev_nums - num(x['question'])
        if extra: err(f'Answer numbers not grounded in evidence/question {q}: {sorted(extra)}')
    cv = x['conversation']
    if cv['is_follow_up']:
        p = byid.get(cv['parent_qa_id'])
        if not p: err(f'Missing parent: {q}')
        elif cv['history'][0]['content'] != p['question'] or cv['history'][1]['content'] != p['answer']['text']:
            err(f'History does not match parent: {q}')
        elif p['metadata']['document_id'] != x['metadata']['document_id']: err(f'Parent in other document: {q}')
    per_doc[x['metadata']['document_id']] += 1
if any(v != 50 for v in per_doc.values()) or len(per_doc) != 200: err('Each of the 200 documents must have exactly 50 records')

doc_split, unit_split = defaultdict(set), defaultdict(set)
for x in items:
    doc_split[x['metadata']['document_id']].add(x['split']); unit_split[x['metadata']['unit']].add(x['split'])
for k, s in list(doc_split.items()) + list(unit_split.items()):
    if len(s) > 1: err(f'Source leakage: {k} in {s}')

print('Documents:', len(docs)); print('Examples:', len(items))
print('Splits:', dict(Counter(x['split'] for x in items)))
print('Question types:', dict(Counter(x['question_type'] for x in items)))
print('Answerability:', dict(Counter(x['answerability'] for x in items)))
if errors:
    print('\nVALIDATION FAILED')
    for e in errors[:50]: print('-', e)
    raise SystemExit(1)
print('\nVALIDATION PASSED')
