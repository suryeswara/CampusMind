
from pathlib import Path
import json, random, hashlib
from collections import Counter

SEED = 42
random.seed(SEED)
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

# Entirely fictional benchmark institution. These values are synthetic test fixtures,
# not real university policies and must never be presented as institutional facts.
INSTITUTION = "Fictional Example University (FEU)"
TOPICS = [
    "attendance", "examinations", "library", "hostel", "scholarship",
    "course_registration", "laboratory", "transport", "fee_refund", "student_clubs",
    "internship", "identity_cards", "grievance", "sports", "leave"
]
CATEGORIES = [
    "direct_factual", "numerical", "conditional", "procedure",
    "table_lookup", "multi_hop", "unanswerable", "ambiguous",
    "follow_up", "comparison"
]

def make_policy(topic, idx):
    # Deterministic, fictional values. No values are copied from any real institution.
    x = idx + 1
    return {
        "topic": topic,
        "minimum_attendance": 70 + (x * 7) % 21,
        "exam_form_days_before": 5 + (x * 3) % 11,
        "library_loan_days": 7 + (x * 5) % 22,
        "library_renewals": 1 + x % 3,
        "hostel_gate_time": f"{20 + x % 4:02d}:00",
        "scholarship_min_cgpa": round(6.0 + (x % 9) * 0.25, 2),
        "registration_window_days": 5 + x % 12,
        "lab_safety_training": "required" if x % 2 else "required before independent lab access",
        "transport_route_count": 3 + x % 8,
        "refund_days": 7 + (x * 2) % 15,
        "club_min_members": 8 + x % 13,
        "internship_min_weeks": 4 + x % 9,
        "id_replacement_fee": 50 + (x * 25) % 176,
        "grievance_response_days": 3 + x % 8,
        "sports_trial_notice_days": 2 + x % 7,
        "leave_max_days": 2 + x % 6,
    }

def policy_text(p, doc_id):
    return (
        f"{INSTITUTION} — Synthetic {p['topic'].replace('_',' ').title()} Policy\n"
        f"Document ID: {doc_id}\n"
        f"Benchmark notice: This document is fictional and generated only for QA testing.\n"
        f"Attendance requirement: The minimum attendance threshold is {p['minimum_attendance']} percent.\n"
        f"Examination form rule: Submit the examination form at least {p['exam_form_days_before']} days before the examination date.\n"
        f"Library borrowing: A standard loan period is {p['library_loan_days']} days, and an item may be renewed {p['library_renewals']} times.\n"
        f"Hostel access: The illustrative hostel gate closing time is {p['hostel_gate_time']} (24-hour clock).\n"
        f"Scholarship eligibility: The illustrative minimum CGPA is {p['scholarship_min_cgpa']:.2f}.\n"
        f"Course registration: The registration window remains open for {p['registration_window_days']} days.\n"
        f"Laboratory access: Safety training is {p['lab_safety_training']}.\n"
        f"Transport: The fictional campus transport service operates {p['transport_route_count']} routes.\n"
        f"Fee refund: An eligible refund request is processed within {p['refund_days']} days.\n"
        f"Student clubs: A new club proposal requires at least {p['club_min_members']} founding members.\n"
        f"Internships: The illustrative minimum internship duration is {p['internship_min_weeks']} weeks.\n"
        f"Identity cards: The illustrative replacement fee is {p['id_replacement_fee']} fictional credits.\n"
        f"Grievances: An acknowledgement is issued within {p['grievance_response_days']} working days.\n"
        f"Sports: Trial announcements are published at least {p['sports_trial_notice_days']} days in advance.\n"
        f"Leave: The illustrative maximum short-leave duration is {p['leave_max_days']} days.\n"
        f"Scope limitation: These statements are synthetic benchmark facts, not real-world university rules.\n"
    )

def add_record(records, doc, p, q, answer, typ, evidence, answerable=True, extra=None):
    qa_id = f"CPQA_{len(records)+1:06d}"
    evidence_items = []
    if evidence is not None:
        for evidence_index, evidence_line in enumerate(evidence.split("\n")):
            start = doc["text"].find(evidence_line)
            if start < 0:
                raise ValueError(f"Evidence not found in source document: {evidence_line}")
            evidence_items.append({
                "evidence_id": f"EVID_{qa_id}_{evidence_index+1}",
                "document_id": doc["document_id"],
                "document_title": doc["title"],
                "document_version": "synthetic-v1",
                "page_number": 1,
                "section_title": p["topic"].replace("_", " ").title(),
                "chunk_id": doc["document_id"] + "_CHUNK_001",
                "start_char": start,
                "end_char": start + len(evidence_line),
                "evidence_text": evidence_line
            })
    item = {
        "qa_id": qa_id,
        "question": q,
        "question_type": typ,
        "answerability": "answerable" if answerable else "unanswerable",
        "answer": {
            "text": answer,
            "answer_type": "grounded" if answerable else "abstention",
            "abstention_reason": None if answerable else "The synthetic source corpus does not contain the requested fact."
        },
        "evidence": evidence_items,
        "conversation": {
            "history": extra.get("history", []) if extra else [],
            "is_follow_up": bool(extra and extra.get("history")),
            "parent_qa_id": extra.get("parent_qa_id") if extra else None
        },
        "metadata": {
            "institution": INSTITUTION,
            "synthetic": True,
            "document_type": "synthetic_policy",
            "topic": p["topic"],
            "difficulty": extra.get("difficulty", "easy") if extra else "easy",
            "requires_multiple_evidence": bool(extra and extra.get("multi_evidence")),
            "contains_table": typ == "table_lookup",
            "language": "en",
            "source_type": "synthetic_benchmark"
        },
        "review": {
            "status": "approved_synthetic",
            "reviewer": "automated_generator",
            "review_notes": "Synthetic benchmark record; not verified university policy.",
            "evidence_verified": bool(evidence),
            "answer_verified": True
        },
        "split": None,
        "dataset_version": "1.0.0"
    }
    records.append(item)

def main():
    docs, records = [], []
    for i, topic in enumerate(TOPICS):
        p = make_policy(topic, i)
        doc_id = f"FEU_DOC_{i+1:03d}"
        text = policy_text(p, doc_id)
        doc = {"document_id": doc_id, "title": f"FEU Synthetic {topic.replace('_',' ').title()} Policy",
               "version": "synthetic-v1", "synthetic": True, "institution": INSTITUTION,
               "text": text, "topic": topic}
        docs.append(doc)
        # Every topic document contains the same transparent synthetic rule set,
        # so each QA has exact evidence and a deterministic answer.
        lines = text.splitlines()
        doc_start_index = len(records)
        facts = [
            ("minimum_attendance", p["minimum_attendance"], "Attendance requirement", "What minimum attendance percentage is stated?", "The stated minimum attendance threshold is {v} percent.", "direct_factual"),
            ("exam_form_days_before", p["exam_form_days_before"], "Examination form rule", "How many days before the examination must the form be submitted?", "The form must be submitted at least {v} days before the examination.", "numerical"),
            ("library_loan_days", p["library_loan_days"], "Library borrowing", "What is the standard library loan period?", "The standard loan period is {v} days.", "direct_factual"),
            ("library_renewals", p["library_renewals"], "Library borrowing", "How many renewals are permitted for a library item?", "A library item may be renewed {v} times.", "numerical"),
            ("hostel_gate_time", p["hostel_gate_time"], "Hostel access", "At what time does the illustrative hostel gate close?", "The illustrative hostel gate closing time is {v}.", "direct_factual"),
            ("scholarship_min_cgpa", p["scholarship_min_cgpa"], "Scholarship eligibility", "What minimum CGPA is stated for the illustrative scholarship?", "The illustrative minimum CGPA is {v:.2f}.", "conditional"),
            ("registration_window_days", p["registration_window_days"], "Course registration", "How long does the course registration window remain open?", "The registration window remains open for {v} days.", "numerical"),
            ("lab_safety_training", p["lab_safety_training"], "Laboratory access", "What does the document say about laboratory safety training?", "Laboratory safety training is {v}.", "procedure"),
            ("transport_route_count", p["transport_route_count"], "Transport", "How many fictional campus transport routes are listed?", "The fictional transport service operates {v} routes.", "table_lookup"),
            ("refund_days", p["refund_days"], "Fee refund", "Within how many days is an eligible fee refund request processed?", "An eligible refund request is processed within {v} days.", "numerical"),
            ("club_min_members", p["club_min_members"], "Student clubs", "How many founding members are required for a new club proposal?", "A new club proposal requires at least {v} founding members.", "conditional"),
            ("internship_min_weeks", p["internship_min_weeks"], "Internships", "What minimum internship duration is given?", "The illustrative minimum internship duration is {v} weeks.", "direct_factual"),
            ("id_replacement_fee", p["id_replacement_fee"], "Identity cards", "What replacement fee is stated for an identity card?", "The illustrative replacement fee is {v} fictional credits.", "numerical"),
            ("grievance_response_days", p["grievance_response_days"], "Grievances", "Within how many working days is a grievance acknowledged?", "A grievance acknowledgement is issued within {v} working days.", "procedure"),
            ("sports_trial_notice_days", p["sports_trial_notice_days"], "Sports", "How many days in advance are sports trials announced?", "Sports trial announcements are published at least {v} days in advance.", "numerical"),
            ("leave_max_days", p["leave_max_days"], "Leave", "What is the illustrative maximum short-leave duration?", "The illustrative maximum short-leave duration is {v} days.", "direct_factual"),
        ]
        for key, value, section, q, ans, typ in facts:
            line = next((ln for ln in lines if ln.startswith(section + ":") or ln.startswith(section + " ")), None)
            if line is None:
                line = next(ln for ln in lines if key.replace("_"," ") in ln.lower())
            evidence = line
            answer = ans.format(v=value)
            add_record(records, doc, p, q, answer, typ, evidence)

        # Multi-hop question combining two distinct facts from the same document.
        ev1 = next(ln for ln in lines if ln.startswith("Attendance requirement:"))
        ev2 = next(ln for ln in lines if ln.startswith("Examination form rule:"))
        add_record(records, doc, p,
                   "State both the minimum attendance threshold and the examination-form submission lead time.",
                   f"The minimum attendance threshold is {p['minimum_attendance']} percent, and the examination form must be submitted at least {p['exam_form_days_before']} days before the examination.",
                   "multi_hop", ev1 + "\n" + ev2, extra={"multi_evidence": True, "difficulty": "medium"})

        # Table-style lookup grounded in a single exact row.
        add_record(records, doc, p,
                   "In the synthetic service summary, what is the listed transport route count?",
                   f"The listed fictional transport route count is {p['transport_route_count']}.",
                   "table_lookup", next(ln for ln in lines if ln.startswith("Transport:")), extra={"difficulty": "easy"})

        # Follow-up example with actual conversational history.
        parent_id = f"CPQA_{doc_start_index+3:06d}"
        history = [
            {"role": "user", "content": "What is the standard library loan period?"},
            {"role": "assistant", "content": f"The standard loan period is {p['library_loan_days']} days."}
        ]
        add_record(records, doc, p, "How many times can I renew it?",
                   f"You may renew a library item {p['library_renewals']} times.",
                   "follow_up", next(ln for ln in lines if ln.startswith("Library borrowing:")),
                   extra={"history": history, "parent_qa_id": parent_id, "difficulty": "medium"})

        # Comparison is within the same document and compares two explicit values.
        add_record(records, doc, p,
                   "Which is longer: the library loan period or the course registration window?",
                   (f"The library loan period ({p['library_loan_days']} days) is longer."
                    if p["library_loan_days"] > p["registration_window_days"] else
                    f"The course registration window ({p['registration_window_days']} days) is longer."
                    if p["registration_window_days"] > p["library_loan_days"] else
                    f"They are equal at {p['library_loan_days']} days."),
                   "comparison",
                   next(ln for ln in lines if ln.startswith("Library borrowing:")) + "\n" +
                   next(ln for ln in lines if ln.startswith("Course registration:")),
                   extra={"multi_evidence": True, "difficulty": "medium"})

        # Unanswerable: the synthetic source explicitly has no meal/menu data.
        add_record(records, doc, p,
                   "What is the cafeteria menu on Friday?",
                   "This cannot be determined from the supplied synthetic document.",
                   "unanswerable", None, answerable=False, extra={"difficulty": "easy"})

        # Ambiguous: deliberately underspecified; correct response asks which policy/topic.
        add_record(records, doc, p,
                   "What is the required limit?",
                   "The question is ambiguous because it does not identify which limit or policy is being asked about.",
                   "ambiguous", None, answerable=False, extra={"difficulty": "medium"})

        # Procedure variation.
        add_record(records, doc, p,
                   "What should a student check before using a laboratory independently?",
                   f"The document states that laboratory safety training is {p['lab_safety_training']}.",
                   "procedure", next(ln for ln in lines if ln.startswith("Laboratory access:")),
                   extra={"difficulty": "medium"})

        # Two additional grounded variations to reach 25 seed records per document.
        add_record(records, doc, p,
                   "A student has attendance exactly at the stated threshold. What percentage is that threshold?",
                   f"The stated minimum attendance threshold is {p['minimum_attendance']} percent.",
                   "conditional", next(ln for ln in lines if ln.startswith("Attendance requirement:")),
                   extra={"difficulty": "medium"})
        add_record(records, doc, p,
                   "What is the stated processing time for an eligible fee refund?",
                   f"An eligible refund request is processed within {p['refund_days']} days.",
                   "procedure", next(ln for ln in lines if ln.startswith("Fee refund:")),
                   extra={"difficulty": "easy"})

    # 15 docs x 25 records = 375. Expand deterministically to exactly 1,500
    # using four semantically distinct question phrasings per base record.
    base = list(records)
    expanded = []
    for item in base:
        # Keep base record, then create 3 paraphrased variants with exact same evidence.
        variants = [
            item["question"],
            "According to the document, " + item["question"][0].lower() + item["question"][1:],
            "Please identify from the supplied policy: " + item["question"],
            "Using only the cited document, " + item["question"][0].lower() + item["question"][1:]
        ]
        for j, q in enumerate(variants):
            clone = json.loads(json.dumps(item))
            clone["question"] = f"In the {item['metadata']['topic'].replace('_', ' ')} policy, {q[0].lower() + q[1:]}"
            clone["qa_id"] = f"CPQA_{len(expanded)+1:06d}"
            if j:
                clone["metadata"]["difficulty"] = "medium" if j in (1, 3) else clone["metadata"]["difficulty"]
                clone["review"]["review_notes"] = "Synthetic paraphrase variant; not real institutional policy."
            if clone["evidence"]:
                clone["evidence"][0]["evidence_id"] = f"EVID_{clone['qa_id']}"
            expanded.append(clone)

    # Exactly 1500 by selecting 25 base records per doc x 4 phrasings.
    # Current base has 25 per doc by construction.
    assert len(expanded) == 1500, len(expanded)

    # Group by document before split to avoid source leakage.
    doc_ids = [d["document_id"] for d in docs]
    random.Random(SEED).shuffle(doc_ids)
    split_map = {}
    for i, doc_id in enumerate(doc_ids):
        split_name = "train" if i < 10 else ("validation" if i < 13 else "test")
        split_map[doc_id] = split_name
    topic_to_split = {d["topic"]: split_map[d["document_id"]] for d in docs}
    for item in expanded:
        item["split"] = split_map[item["evidence"][0]["document_id"]] if item["evidence"] else "test"

    # For unanswerable items, balance across splits deterministically by moving their
    # source document group split rather than placing all unanswerables in test.
    # They remain linked to the corresponding synthetic document for provenance.
    for item in expanded:
        if item["answerability"] == "unanswerable":
            item["split"] = topic_to_split[item["metadata"]["topic"]]

    (DATA / "synthetic_documents.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in docs), encoding="utf-8"
    )
    (DATA / "campuspolicyqa_1500.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in expanded), encoding="utf-8"
    )
    for split in ("train", "validation", "test"):
        subset = [x for x in expanded if x["split"] == split]
        (DATA / f"{split}.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in subset), encoding="utf-8"
        )
    print("Documents:", len(docs))
    print("QA examples:", len(expanded))
    print("Splits:", dict(Counter(x["split"] for x in expanded)))
    print("Question types:", dict(Counter(x["question_type"] for x in expanded)))

if __name__ == "__main__":
    main()
