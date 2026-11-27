"""Simple BM25 document retrieval baseline for the synthetic CampusPolicyQA test split."""
from pathlib import Path
import json, re, argparse
from collections import defaultdict
import math
from collections import Counter
ROOT = Path(__file__).resolve().parents[1]

def tokens(s): return re.findall(r'\w+', s.lower())
def load(path): return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--k', type=int, default=5)
    args = ap.parse_args()
    docs = load(ROOT/'data'/'synthetic_documents.jsonl')
    test = load(ROOT/'data'/'test.jsonl')
    corpus = [tokens(d['title']+' '+d['text']) for d in docs]
    doc_len = [len(x) for x in corpus]
    avgdl = sum(doc_len) / max(len(doc_len), 1)
    df = Counter()
    for terms in corpus:
        df.update(set(terms))
    n_docs = len(corpus)
    def bm25_scores(query_terms, k1=1.5, b=0.75):
        q_counts = Counter(query_terms)
        scores = [0.0] * n_docs
        for term, qf in q_counts.items():
            idf = math.log(1 + (n_docs - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
            for i, terms in enumerate(corpus):
                tf = terms.count(term)
                denom = tf + k1 * (1 - b + b * doc_len[i] / max(avgdl, 1))
                scores[i] += idf * (tf * (k1 + 1) / denom) * qf
        return scores
    hits, rr, n = 0, 0.0, 0
    for item in test:
        if item['answerability'] != 'answerable' or not item['evidence']:
            continue
        gold = {e['document_id'] for e in item['evidence']}
        scores = bm25_scores(tokens(item['question']))
        ranking = sorted(range(len(docs)), key=lambda i: scores[i], reverse=True)[:args.k]
        n += 1
        for rank, idx in enumerate(ranking, 1):
            if docs[idx]['document_id'] in gold:
                hits += 1
                rr += 1/rank
                break
    print(f'Answerable test questions: {n}')
    print(f'Recall@{args.k}: {hits/max(n,1):.4f} ({hits}/{n})')
    print(f'MRR@{args.k}: {rr/max(n,1):.4f}')
    print('Note: synthetic corpus benchmark only; it is not a measurement of your production CampusGPT documents.')
if __name__ == '__main__': main()
