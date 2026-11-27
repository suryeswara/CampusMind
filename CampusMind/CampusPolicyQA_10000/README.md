# CampusPolicyQA — 10,000-example synthetic benchmark (v2.0.0)

## Important: what this dataset is

A **synthetic** dataset for developing and testing the CampusGPT pipeline. It contains 200 fictional Example University (FEU) handbooks and 10,000 QA records. Every institution name, policy value, deadline, fee and threshold is fictional. **It is not your university's real policy and must not be used as a production knowledge base or published as campus guidance.**

## What changed from the 1,500-example version

The 1,500 set was 25 question intents x 4 prefix rewordings x 15 near-identical documents, so scaling it by adding more prefixes would only add duplicates. This version instead adds real variety:

- 200 handbooks (40 schools x 5 editions), each with its own values, section order, wording variants (2-3 phrasings per rule) and a 10-row summary table. Questions name the school and edition, so retrieval must pick the right handbook among near-twins.
- 27 policy facts per handbook (up from 16), 3-4 hand-written question phrasings per fact.
- New reasoning types: threshold checks, arithmetic (totals, fines, refunds, date deadlines, ceilings), comparisons, 3-fact multi-hop.
- Follow-ups whose history is a real parent record in the dataset (`parent_qa_id`).
- Ambiguous questions now have `answerability = "ambiguous"` and `answer_type = "clarification"` (previously labelled unanswerable).
- Pages (3 per handbook) and 800/100-character chunks are real; evidence has the correct `page_number` and `chunk_id`.
- Splits are grouped by **school** (all 5 editions of a school stay together): train 28 schools / 7,000, validation 6 / 1,500, test 6 / 1,500.

## Layout

```text
data/synthetic_documents.jsonl   200 handbooks (text, pages, chunks)
data/campuspolicyqa_10000.jsonl  all records
data/train|validation|test.jsonl splits
scripts/generate_dataset.py      deterministic generator (seed 42)
scripts/validate_dataset.py      schema, offsets, leakage, follow-up and numeric-grounding checks
evaluation/                      BM25 retrieval baseline, Ollama/Groq generation eval (gold evidence + history)
reports/dataset_stats.json       counts and diversity statistics
```

Per handbook, 50 records: 11 direct_factual, 8 numerical, 6 conditional, 5 procedure, 4 table_lookup, 4 multi_hop, 3 comparison, 3 follow_up, 4 unanswerable, 2 ambiguous. Overall 8,800 answerable, 800 unanswerable, 400 ambiguous. Records keep the original schema; `metadata` adds `unit`, `edition`, `document_id`, `topics`, `fact_keys`, `reasoning`.

## Reproduce

```bash
python scripts/generate_dataset.py
python scripts/validate_dataset.py
python evaluation/evaluate_retrieval.py --k 5
python evaluation/evaluate_ollama.py --provider ollama --model llama3.2 --limit 50
```

## Limitations (please read)

- The question wording comes from templates (about 2,300 distinct question skeletons after masking numbers, dates and school names), and the same templates appear in all splits. Document-grouped splits stop value leakage, not template leakage, so scores will be optimistic.
- Answers are generated programmatically and checked by the validator, not by humans.
- For realistic phrasing, paraphrase a sample with an LLM and review it by hand, and build a separate real-policy test set from official documents. Do not mix it with this one.
