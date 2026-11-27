"""Evaluate a local Ollama model on held-out QA examples using gold evidence."""
from pathlib import Path
import json, argparse, re, requests, os
ROOT = Path(__file__).resolve().parents[1]

def load(path): return [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]
def norm(s): return re.sub(r'[^a-z0-9 ]', ' ', s.lower()).split()
def f1(pred, gold):
    p, g = norm(pred), norm(gold)
    if not p or not g: return 0.0
    common = sum((__import__('collections').Counter(p) & __import__('collections').Counter(g)).values())
    if not common: return 0.0
    precision, recall = common/len(p), common/len(g)
    return 2*precision*recall/(precision+recall)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='llama3.2')
    ap.add_argument('--host', default='http://localhost:11434')
    ap.add_argument('--provider', choices=['ollama', 'groq'], default='ollama')
    ap.add_argument('--limit', type=int, default=0, help='0 evaluates the entire test split')
    args = ap.parse_args()
    items = load(ROOT/'data'/'test.jsonl')
    if args.limit: items = items[:args.limit]
    scores, abstain_correct, abstain_total = [], 0, 0
    out = []
    for i, item in enumerate(items, 1):
        context = '\n'.join(e['evidence_text'] for e in item['evidence'])
        if not context: context = '[No supporting evidence found in the supplied corpus.]'
        hist = ''.join(f"{m['role'].title()}: {m['content']}\n" for m in item['conversation']['history'])
        hist = f'Conversation so far:\n{hist}\n' if hist else ''
        prompt = f'''You are evaluating a fictional synthetic university-policy QA benchmark. Use only the evidence. If the evidence does not answer the question, say that the information is not available. Do not invent facts.\n\nEvidence:\n{context}\n\n{hist}Question: {item['question']}\nAnswer:'''
        if args.provider == 'ollama':
            response = requests.post(args.host.rstrip('/')+'/api/generate', json={
                'model': args.model, 'prompt': prompt, 'stream': False,
                'options': {'temperature': 0}
            }, timeout=180)
            response.raise_for_status()
            prediction = response.json().get('response', '').strip()
        else:
            api_key = os.getenv('GROQ_API_KEY')
            if not api_key:
                raise SystemExit('Set GROQ_API_KEY before using --provider groq')
            response = requests.post('https://api.groq.com/openai/v1/chat/completions',
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json={'model': args.model, 'temperature': 0,
                      'messages': [{'role': 'user', 'content': prompt}]}, timeout=180)
            response.raise_for_status()
            prediction = response.json()['choices'][0]['message']['content'].strip()
        expected = item['answer']['text']
        if item['answerability'] == 'answerable':
            scores.append(f1(prediction, expected))
        else:
            abstain_total += 1
            low = prediction.lower()
            if any(x in low for x in ['not available', 'not provided', 'cannot be determined', 'ambiguous', 'please clarify', 'not specified', 'does not state', 'please specify', 'not stated']):
                abstain_correct += 1
        out.append({'qa_id': item['qa_id'], 'question': item['question'], 'expected': expected,
                    'prediction': prediction, 'answerability': item['answerability']})
        if i % 10 == 0: print(f'Evaluated {i}/{len(items)}')
    (ROOT/'reports'/'ollama_predictions.json').write_text(json.dumps(out, indent=2), encoding='utf-8')
    print('Provider:', args.provider)
    print('Model:', args.model)
    print('Evaluated:', len(items))
    print('Mean token F1 (answerable only):', round(sum(scores)/max(len(scores),1), 4))
    print('Abstention/clarification heuristic accuracy:', f'{abstain_correct}/{abstain_total}')
    print('Predictions: reports/ollama_predictions.json')
    print('This evaluates generation with gold evidence supplied; it does not measure retrieval.')
if __name__ == '__main__': main()
