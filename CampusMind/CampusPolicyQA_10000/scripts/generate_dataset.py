#!/usr/bin/env python3
"""CampusPolicyQA-10000 generator (fully synthetic, deterministic, seed 42).

200 fictional handbooks (40 schools x 5 editions) x 50 QA records = 10,000 records.
Every institution name, value, deadline and fee is fictional test data.
"""
from pathlib import Path
import json, random, math, datetime, hashlib, re
from collections import Counter

SEED = 42
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
INSTITUTION = "Fictional Example University (FEU)"
VERSION = "2.0.0"
EDITIONS = [2022, 2023, 2024, 2025, 2026]
AREAS = ["Engineering", "Humanities", "Management", "Life Sciences", "Law", "Design", "Education",
         "Computing", "Architecture", "Pharmacy", "Public Health", "Mathematics", "Physics", "Chemistry",
         "Economics", "Media Studies", "Agriculture", "Marine Studies", "Nursing", "Fine Arts", "Linguistics",
         "Environmental Studies", "Social Work", "Hospitality", "Aviation", "Data Science", "Robotics",
         "Psychology", "Geosciences", "Urban Planning", "Veterinary Studies", "Sports Science", "Theology",
         "Biotechnology", "Materials Science", "Statistics", "Philosophy", "History", "Music", "Theatre"]
UNITS = [f"School of {a}" for a in AREAS]
QUOTA = {"direct_factual": 11, "numerical": 8, "conditional": 6, "procedure": 5, "table_lookup": 4,
         "multi_hop": 4, "comparison": 3, "follow_up": 3, "unanswerable": 4, "ambiguous": 2}
assert sum(QUOTA.values()) == 50


def fmt(v):
    return f"{v:.2f}" if isinstance(v, float) else str(v)


def render(tpl, v):
    return tpl.format(v=fmt(v), s="" if v == 1 else "s")


def cap(s):
    return s[0].upper() + s[1:]


def fdate(d):
    return f"{d.day} {d.strftime('%B')} {d.year}"


# ---------------------------------------------------------------- facts
FACTS = []


def F(key, topic, qtype, gen, lines, label, frag, qs, unit="days"):
    FACTS.append(dict(key=key, topic=topic, qtype=qtype, gen=gen, lines=lines, label=label,
                      frag=frag, qs=qs, unit=unit))


F("attendance_pct", "attendance", "direct_factual", lambda r, v: r.randint(65, 90),
  ["Attendance requirement: The minimum attendance threshold is {v} percent.",
   "Attendance: Students must attend at least {v} percent of scheduled classes.",
   "Attendance rule: A minimum attendance of {v} percent is required in every course."],
  "minimum attendance percentage", "the minimum attendance requirement is {v} percent",
  ["what minimum attendance percentage is required", "what is the minimum attendance threshold",
   "what share of scheduled classes must a student attend at minimum"], "percent")
F("exam_form_days", "examinations", "numerical", lambda r, v: r.randint(4, 15),
  ["Examination form rule: Submit the examination form at least {v} days before the examination date.",
   "Examination forms: Forms are due no later than {v} days prior to the examination date.",
   "Examinations: A student must submit the examination form {v} or more days before the examination date."],
  "examination form lead time", "the examination form must be submitted at least {v} days before the examination",
  ["how many days before the examination must the form be submitted",
   "how early must the examination form be handed in",
   "what is the submission lead time for the examination form"])
F("registration_days", "course_registration", "numerical", lambda r, v: r.randint(5, 16),
  ["Course registration: The registration window remains open for {v} days.",
   "Registration period: Course registration stays open for {v} days.",
   "Registration: Students have {v} days to register for courses once the window opens."],
  "course registration window", "the course registration window is {v} days long",
  ["how long does the course registration window stay open", "for how many days can students register for courses",
   "how many days long is the registration period"])
F("add_drop_days", "course_registration", "numerical", lambda r, v: r.randint(3, 10),
  ["Add/drop: A course may be added or dropped within {v} days after the registration window closes.",
   "Add and drop period: Students may change their course selection for {v} days after registration closes."],
  "add/drop period", "the add/drop period is {v} days",
  ["how long after registration closes can a course be added or dropped", "how many days does the add/drop period last",
   "for how many days may students change their course selection after registration"])
F("library_loan_days", "library", "direct_factual", lambda r, v: r.randint(7, 28),
  ["Library borrowing: A standard loan period is {v} days.",
   "Library loans: Items are lent for a standard period of {v} days.",
   "Loan period: The standard library loan lasts {v} days."],
  "standard library loan period", "the standard library loan period is {v} days",
  ["what is the standard library loan period", "for how many days can a student borrow a library item",
   "how long is a standard library loan"])
F("library_renewals", "library", "numerical", lambda r, v: r.randint(1, 4),
  ["Library renewals: An item may be renewed {v} time{s}, and each renewal extends the loan by one standard loan period.",
   "Renewals: A borrower may renew an item {v} time{s}; every renewal adds one standard loan period.",
   "Library renewal rule: Up to {v} renewal{s} are permitted, each extending the loan by one standard loan period."],
  "number of permitted library renewals", "a library item may be renewed {v} time{s}",
  ["how many times can a library item be renewed", "how many renewals are permitted for a library item",
   "what is the renewal limit for a borrowed library item"], "times")
F("fine_per_day", "library", "numerical", lambda r, v: r.randint(2, 10),
  ["Library fines: An overdue item is charged {v} fictional credits per day.",
   "Overdue charges: The library fine is {v} fictional credits for each day an item is overdue."],
  "overdue library fine per day", "the overdue library fine is {v} fictional credits per day",
  ["how much is the overdue library fine per day", "what is charged per day for an overdue library item",
   "what is the daily fine for returning a library item late"], "fictional credits")
F("hostel_gate", "hostel", "direct_factual", lambda r, v: f"{r.choice([20, 21, 22, 23]):02d}:00",
  ["Hostel access: The illustrative hostel gate closing time is {v} (24-hour clock).",
   "Hostel gate: The gate closes at {v} (24-hour clock) every night.",
   "Hostel curfew: Students must be inside the gate by {v} (24-hour clock)."],
  "hostel gate closing time", "the hostel gate closes at {v}",
  ["at what time does the hostel gate close", "what is the hostel gate closing time",
   "by what time must students be inside the hostel gate"], "time")
F("guest_hours", "hostel", "direct_factual",
  lambda r, v: f"{r.choice([h for h in (17, 18, 19, 20) if h <= int(v['hostel_gate'][:2])]):02d}:00",
  ["Hostel guests: Visitors may stay until {v} (24-hour clock).",
   "Visiting hours: Hostel guests must leave by {v} (24-hour clock)."],
  "latest hostel visiting time", "hostel guests may stay until {v}",
  ["until what time may hostel guests stay", "what is the latest visiting time for hostel guests",
   "when must visitors leave the hostel"], "time")
F("scholarship_cgpa", "scholarship", "direct_factual", lambda r, v: round(6.0 + r.randrange(0, 13) * 0.25, 2),
  ["Scholarship eligibility: The illustrative minimum CGPA is {v}.",
   "Scholarship CGPA rule: Applicants need a CGPA of at least {v}.",
   "Scholarship criterion: A minimum CGPA of {v} is required."],
  "minimum scholarship CGPA", "the minimum scholarship CGPA is {v}",
  ["what minimum CGPA is required for the scholarship", "what CGPA must a student hold to be eligible for the scholarship",
   "what is the scholarship CGPA cut-off"], "CGPA")
F("scholarship_credits", "scholarship", "numerical", lambda r, v: r.randint(12, 24),
  ["Scholarship credits: A recipient must complete at least {v} credits per semester.",
   "Scholarship workload: Recipients are expected to complete a minimum of {v} credits each semester."],
  "scholarship credit requirement", "scholarship recipients must complete at least {v} credits per semester",
  ["how many credits must a scholarship recipient complete each semester",
   "what is the per-semester credit requirement for scholarship recipients",
   "how many credits per semester are needed by a scholarship recipient"], "credits")
F("refund_days", "fee_refund", "numerical", lambda r, v: r.randint(7, 21),
  ["Fee refund: An eligible refund request is processed within {v} days.",
   "Refund processing: Eligible refunds are paid out within {v} days of the request.",
   "Refunds: The finance office processes an eligible refund request in {v} days or fewer."],
  "refund processing time", "an eligible refund request is processed within {v} days",
  ["within how many days is an eligible fee refund processed", "how long does an eligible refund request take to process",
   "what is the refund processing time"])
F("refund_percent", "fee_refund", "numerical", lambda r, v: r.choice([50, 60, 70, 75, 80, 85, 90]),
  ["Refund percentage: A withdrawal before the semester starts receives a refund of {v} percent of the fees paid.",
   "Withdrawal refunds: Students who withdraw before the semester begins are refunded {v} percent of fees paid."],
  "pre-semester refund percentage", "a withdrawal before the semester starts receives {v} percent of the fees paid",
  ["what percentage of fees is refunded for a withdrawal before the semester starts",
   "how much of the fee is refunded if a student withdraws before the semester begins",
   "what refund percentage applies to a pre-semester withdrawal"], "percent")
F("id_fee", "identity_cards", "numerical", lambda r, v: r.choice(range(50, 251, 25)),
  ["Identity cards: The illustrative replacement fee is {v} fictional credits.",
   "ID replacement: A replacement identity card costs {v} fictional credits.",
   "Identity card fee: Replacing an identity card requires a payment of {v} fictional credits."],
  "identity card replacement fee", "the identity card replacement fee is {v} fictional credits",
  ["what is the replacement fee for an identity card", "how much does it cost to replace a lost identity card",
   "what fee applies to a replacement identity card"], "fictional credits")
F("lab_safety", "laboratory", "direct_factual",
  lambda r, v: r.choice(["required", "required before independent laboratory access",
                         "repeated at the start of every semester"]),
  ["Laboratory access: Safety training is {v}.",
   "Lab safety: Safety training is {v} for laboratory use.",
   "Laboratory rule: Safety training is {v}."],
  "laboratory safety training rule", "laboratory safety training is {v}",
  ["what does the handbook say about laboratory safety training",
   "is safety training required for laboratory access, and in what form",
   "what is the rule on safety training for lab access"], "rule")
F("lab_group", "laboratory", "numerical", lambda r, v: r.randint(3, 8),
  ["Laboratory groups: A single lab group may include at most {v} students.",
   "Lab group size: No more than {v} students may work in one laboratory group."],
  "maximum laboratory group size", "a laboratory group may include at most {v} students",
  ["how many students may be in one laboratory group", "what is the maximum laboratory group size",
   "what is the largest allowed lab group"], "students")
F("routes", "transport", "direct_factual", lambda r, v: r.randint(3, 10),
  ["Transport: The fictional campus transport service operates {v} routes.",
   "Campus buses: The transport service runs {v} routes.",
   "Transport routes: There are {v} routes in the campus transport network."],
  "number of campus transport routes", "the campus transport service operates {v} routes",
  ["how many campus transport routes are operated", "how many routes does the campus transport service run",
   "what is the number of transport routes"], "routes")
F("first_bus", "transport", "direct_factual", lambda r, v: r.choice(["06:30", "07:00", "07:30", "08:00"]),
  ["Bus timing: The first campus bus departs at {v} (24-hour clock).",
   "First departure: The earliest campus bus leaves at {v} (24-hour clock)."],
  "first bus departure time", "the first campus bus departs at {v}",
  ["at what time does the first campus bus depart", "what is the departure time of the first campus bus",
   "when does the earliest campus bus leave"], "time")
F("club_members", "student_clubs", "numerical", lambda r, v: r.randint(8, 20),
  ["Student clubs: A new club proposal requires at least {v} founding members.",
   "Club formation: A proposal needs a minimum of {v} founding members."],
  "founding members required for a club", "a new club needs at least {v} founding members",
  ["how many founding members are needed for a new club proposal",
   "what is the minimum number of founding members for a club",
   "how many students must found a new club at minimum"], "members")
F("club_advisors", "student_clubs", "numerical", lambda r, v: r.randint(1, 3),
  ["Club advisors: A club proposal must name {v} faculty advisor{s}.",
   "Club supervision: Every proposed club needs {v} faculty advisor{s} listed on the proposal."],
  "faculty advisors required for a club", "a club proposal must name {v} faculty advisor{s}",
  ["how many faculty advisors must a club proposal name", "what number of faculty advisors does a club proposal require",
   "how many advisors must be listed on a club proposal"], "advisors")
F("sports_notice", "sports", "direct_factual", lambda r, v: r.randint(2, 8),
  ["Sports: Trial announcements are published at least {v} days in advance.",
   "Sports trials: The athletics office announces trials a minimum of {v} days ahead."],
  "sports trial notice period", "sports trials are announced at least {v} days in advance",
  ["how many days in advance are sports trials announced", "how much notice is given for sports trials",
   "what is the minimum advance notice for sports trial announcements"])
F("leave_max", "leave", "direct_factual", lambda r, v: r.randint(3, 7),
  ["Leave: The illustrative maximum short-leave duration is {v} days.",
   "Short leave: A student may take at most {v} days of short leave at a time.",
   "Leave limit: Short leave may not exceed {v} days."],
  "maximum short-leave duration", "the maximum short-leave duration is {v} days",
  ["what is the maximum short-leave duration", "how many days of short leave may a student take at most",
   "what is the longest permitted short leave"])
F("leave_cert", "leave", "numerical", lambda r, v: r.randint(2, v["leave_max"] - 1),
  ["Medical certificate: Short leave longer than {v} days requires a medical certificate.",
   "Leave documentation: A medical certificate must accompany any short leave longer than {v} days."],
  "medical-certificate threshold for short leave",
  "a medical certificate is required for short leave longer than {v} days",
  ["after how many days of short leave is a medical certificate required",
   "what is the leave length beyond which a medical certificate is needed",
   "from what duration does short leave need a medical certificate"])
F("internship_weeks", "internship", "direct_factual", lambda r, v: r.randint(4, 12),
  ["Internships: The illustrative minimum internship duration is {v} weeks.",
   "Internship duration: An internship must last at least {v} weeks.",
   "Internship rule: A minimum of {v} weeks of internship work is required."],
  "minimum internship duration", "the minimum internship duration is {v} weeks",
  ["what is the minimum internship duration", "how many weeks must an internship last at minimum",
   "what is the shortest internship that is accepted"], "weeks")
F("internship_credits", "internship", "numerical", lambda r, v: r.randint(2, 8),
  ["Internship credit: An approved internship earns up to {v} credits.",
   "Internship credits: Credit for an approved internship is capped at {v} credits."],
  "maximum internship credit", "an approved internship earns up to {v} credits",
  ["how many credits can an approved internship earn at most", "what is the maximum credit for an approved internship",
   "up to how many credits does an approved internship earn"], "credits")
F("grievance_ack", "grievance", "numerical", lambda r, v: r.randint(2, 8),
  ["Grievances: An acknowledgement is issued within {v} working days.",
   "Grievance acknowledgement: The grievance cell acknowledges every grievance within {v} working days."],
  "grievance acknowledgement time", "a grievance is acknowledged within {v} working days",
  ["within how many working days is a grievance acknowledged", "how long does it take to acknowledge a grievance",
   "what is the grievance acknowledgement time"], "working days")
F("grievance_res", "grievance", "numerical", lambda r, v: r.randint(5, 20),
  ["Grievance resolution: A decision is issued within {v} working days after acknowledgement.",
   "Grievance decision: The grievance cell issues its decision within {v} working days of the acknowledgement."],
  "grievance decision time", "a grievance decision is issued within {v} working days after acknowledgement",
  ["within how many working days after acknowledgement is a grievance decision issued",
   "how long after acknowledgement does a grievance decision arrive",
   "what is the time limit for a grievance decision"], "working days")

FACT = {f["key"]: f for f in FACTS}
SECTIONS = [
    ("Academic Requirements", ["attendance_pct", "exam_form_days", "registration_days", "add_drop_days"]),
    ("Library Services", ["library_loan_days", "library_renewals", "fine_per_day"]),
    ("Hostel and Campus Access", ["hostel_gate", "guest_hours", "routes", "first_bus"]),
    ("Scholarships and Fees", ["scholarship_cgpa", "scholarship_credits", "refund_days", "refund_percent", "id_fee"]),
    ("Laboratories", ["lab_safety", "lab_group"]),
    ("Student Life", ["club_members", "club_advisors", "sports_notice", "leave_max", "leave_cert"]),
    ("Internships", ["internship_weeks", "internship_credits"]),
    ("Grievances", ["grievance_ack", "grievance_res"]),
]
TABLE_ROWS = [("Library loan period", "library_loan_days", "days"), ("Library renewals", "library_renewals", "times"),
              ("Registration window", "registration_days", "days"), ("Add/drop period", "add_drop_days", "days"),
              ("Refund processing time", "refund_days", "days"),
              ("Grievance acknowledgement", "grievance_ack", "working days"),
              ("Grievance decision", "grievance_res", "working days"), ("Sports trial notice", "sports_notice", "days"),
              ("Maximum short leave", "leave_max", "days"), ("Examination form lead time", "exam_form_days", "days"),
              ("Minimum internship duration", "internship_weeks", "weeks"),
              ("Maximum lab group size", "lab_group", "students"), ("Transport routes", "routes", "routes"),
              ("Club founding members", "club_members", "members"),
              ("Identity card replacement fee", "id_fee", "fictional credits")]


# ---------------------------------------------------------------- documents
def make_chunks(doc_id, text, size=800, overlap=100):
    chunks, start, k = [], 0, 1
    while start < len(text):
        end = min(start + size, len(text))
        chunks.append({"chunk_id": f"{doc_id}_CHUNK_{k:03d}", "start_char": start, "end_char": end})
        if end == len(text):
            break
        start += size - overlap
        k += 1
    return chunks


def build_doc(idx):
    r = random.Random(SEED * 100003 + idx)
    unit_idx, ed_idx = divmod(idx, len(EDITIONS))
    unit, year = UNITS[unit_idx], EDITIONS[ed_idx]
    doc_id = f"FEU_DOC_{idx + 1:03d}"
    vals = {}
    for f in FACTS:
        vals[f["key"]] = f["gen"](r, vals)
    line_tpl = {f["key"]: r.randrange(len(f["lines"])) for f in FACTS}
    lines = {f["key"]: render(f["lines"][line_tpl[f["key"]]], vals[f["key"]]) for f in FACTS}
    title = f"FEU {unit} Student Policy Handbook ({year} edition)"
    blocks = []  # (block_text)
    head = (f"{INSTITUTION} — {unit} Student Policy Handbook ({year} edition)\nDocument ID: {doc_id}\n"
            f"Benchmark notice: This document is fictional and generated only for QA testing.\n"
            f"Applicability: This handbook applies to students admitted to the {unit} under the {year} edition.\n"
            f"Definitions: In this handbook, 'student' means a student currently enrolled in the {unit}.\n")
    secs = SECTIONS[:]
    r.shuffle(secs)
    for n, (name, keys) in enumerate(secs, 1):
        ks = keys[:]
        r.shuffle(ks)
        blocks.append(f"\nSection {n}: {name}\n" + "".join(lines[k] + "\n" for k in ks))
    rows = r.sample(TABLE_ROWS, 10)
    table_lines = {}
    t = "\nService summary table (values repeat the statements above):\n| Service | Limit | Unit |\n"
    for label, key, unit_s in rows:
        ln = f"| {label} | {vals[key]} | {unit_s} |"
        table_lines[label] = (ln, key, unit_s)
        t += ln + "\n"
    blocks.append(t)
    blocks.append("\nScope limitation: These statements are synthetic benchmark facts, not real-world university rules.\n")
    text = head + "".join(blocks)
    # pages: head + blocks grouped into 3 pages
    offs, pos = [], len(head)
    starts = [0]
    for b in blocks:
        starts.append(pos)
        pos += len(b)
    bounds = [0, starts[4], starts[7], len(text)]  # blocks 1-3 / 4-6 / rest
    pages = [{"page_number": i + 1, "start_char": bounds[i], "end_char": bounds[i + 1]} for i in range(3)]
    for ln in list(lines.values()) + [x[0] for x in table_lines.values()]:
        assert text.count(ln) == 1, ln
    return dict(document_id=doc_id, title=title, version="synthetic-v1", synthetic=True, institution=INSTITUTION,
                unit=unit, edition=year, text=text, pages=pages, chunks=make_chunks(doc_id, text),
                _vals=vals, _lines=lines, _table=table_lines, _unit_idx=unit_idx)


# ---------------------------------------------------------------- question helpers
def ctxq(core, d, r):
    c = core.strip().rstrip("?")
    U, Y = d["unit"], d["edition"]
    s = r.randrange(5)
    q = [f"In the {U} {Y} handbook, {c}",
         f"According to the {U} policy handbook ({Y} edition), {c}",
         f"{cap(c)} according to the {U} {Y} handbook",
         f"Per the {Y} edition of the {U} handbook, {c}",
         f"For students of the {U} ({Y} edition), {c}"][s]
    return cap(q) + "?"


def spec(q, ans, qtype, ev, reasoning, diff, keys, answerability="answerable", **kw):
    return dict(question=q, answer=ans, qtype=qtype, evidence=ev, reasoning=reasoning, difficulty=diff,
                fact_keys=keys, answerability=answerability, **kw)


def frag(d, key):
    return render(FACT[key]["frag"], d["_vals"][key])


def sentence(d, key):
    return cap(frag(d, key)) + "."


def fact_spec(d, r, key):
    f = FACT[key]
    q = ctxq(r.choice(f["qs"]), d, r)
    a = r.choice([sentence(d, key), f"According to the handbook, {frag(d, key)}."])
    return spec(q, a, f["qtype"], [d["_lines"][key]], "lookup", "easy", [key])


def vs(n):
    return "" if n == 1 else "s"


# ---- conditional
def cond_list(d, r):
    V = d["_vals"]
    L = d["_lines"]
    out = {}
    v = V["attendance_pct"]
    x = min(100, v + r.choice([-8, -4, -2, -1, 0, 1, 3, 6]))
    ok = x >= v
    out["attendance"] = (r.choice([f"a student attended {x} percent of scheduled classes; does that meet the minimum attendance requirement",
                                   f"would an attendance of {x} percent satisfy the attendance rule"]),
                         f"Yes. The minimum is {v} percent, so {x} percent meets the requirement." if ok else
                         f"No. The minimum is {v} percent, so {x} percent falls short of the requirement.",
                         ["attendance_pct"])
    v = V["scholarship_cgpa"]
    x = round(max(4.0, v + r.choice([-0.75, -0.5, -0.25, -0.1, 0, 0.1, 0.25, 0.5])), 2)
    ok = x >= v
    out["cgpa"] = (r.choice([f"a student has a CGPA of {x:.2f}; does that meet the scholarship's minimum CGPA requirement",
                             f"is a CGPA of {x:.2f} high enough for the scholarship, ignoring other criteria"]),
                   f"Yes. The minimum CGPA is {v:.2f}, so {x:.2f} meets it." if ok else
                   f"No. The minimum CGPA is {v:.2f}, so {x:.2f} is below it.", ["scholarship_cgpa"])
    v = V["club_members"]
    x = max(2, v + r.choice([-4, -2, -1, 0, 1, 3]))
    ok = x >= v
    out["club"] = (f"ignoring other requirements, can a group of {x} students propose a new club",
                   f"Yes. At least {v} founding members are required, and {x} is enough." if ok else
                   f"No. At least {v} founding members are required, and {x} is not enough.", ["club_members"])
    v = V["internship_weeks"]
    x = max(2, v + r.choice([-3, -2, -1, 0, 1, 4]))
    ok = x >= v
    out["internship"] = (f"an internship lasts {x} weeks; does it meet the minimum duration",
                         f"Yes. The minimum is {v} weeks, so {x} weeks meets it." if ok else
                         f"No. The minimum is {v} weeks, so {x} weeks is too short.", ["internship_weeks"])
    v = V["leave_max"]
    x = max(2, v + r.choice([-2, -1, 0, 1, 2, 3]))
    ok = x <= v
    out["leave"] = (f"a student requests {x} days of short leave; is that within the maximum",
                    f"Yes. The maximum is {v} days, so {x} days is allowed." if ok else
                    f"No. The maximum is {v} days, so {x} days exceeds it.", ["leave_max"])
    v = V["leave_cert"]
    x = max(2, v + r.choice([-2, -1, 0, 1, 2, 3]))
    ok = x > v
    out["cert"] = (f"a student takes {x} days of short leave; is a medical certificate required",
                   f"Yes. A certificate is required for leave longer than {v} days, and {x} days is longer." if ok else
                   f"No. A certificate is required only for leave longer than {v} days, and {x} days is not longer.",
                   ["leave_cert"])
    v = V["exam_form_days"]
    x = max(2, v + r.choice([-3, -1, 0, 1, 2, 5]))
    ok = x >= v
    out["examform"] = (f"a student submits the examination form {x} days before the examination; is that on time",
                       f"Yes. The form is due at least {v} days before the examination, and {x} days is enough." if ok else
                       f"No. The form is due at least {v} days before the examination, and {x} days is too late.",
                       ["exam_form_days"])
    v = V["lab_group"]
    x = max(2, v + r.choice([-2, -1, 0, 1, 2, 4]))
    ok = x <= v
    out["labgroup"] = (f"a laboratory session puts {x} students in a single group; is that allowed",
                       f"Yes. A group may include at most {v} students, and {x} is within that limit." if ok else
                       f"No. A group may include at most {v} students, and {x} exceeds that limit.", ["lab_group"])
    return out


# ---- computed numerical
def num_list(d, r):
    V = d["_vals"]
    out = {}
    l, n = V["library_loan_days"], V["library_renewals"]
    out["libtotal"] = ("what is the longest total time a student can keep one item, counting the standard loan plus every permitted renewal",
                       f"The standard loan is {l} days and each of the {n} renewal{vs(n)} adds {l} days, so the longest total is {l * (n + 1)} days.",
                       ["library_loan_days", "library_renewals"])
    f, dd = V["fine_per_day"], r.randint(2, 15)
    out["fine"] = (f"an item is returned {dd} days late; what fine is charged",
                   f"The fine is {f} fictional credits per day, so {dd} days overdue costs {dd * f} fictional credits.",
                   ["fine_per_day"])
    p, fee = V["refund_percent"], r.choice(range(20000, 90001, 5000))
    assert fee * p % 100 == 0
    out["refund"] = (f"a student paid {fee:,} fictional credits in fees and withdraws before the semester starts; how much is refunded",
                     f"A withdrawal before the semester starts receives {p} percent of the fees paid, so {fee * p // 100:,} fictional credits are refunded.",
                     ["refund_percent"])
    ex = datetime.date(2027, 1, 10) + datetime.timedelta(days=r.randint(0, 330))
    v = V["exam_form_days"]
    out["examdate"] = (f"an examination is scheduled for {fdate(ex)}; what is the latest date the examination form can be submitted",
                       f"The form must be submitted at least {v} days before the examination, so the latest date is {fdate(ex - datetime.timedelta(days=v))}.",
                       ["exam_form_days"])
    a, rs = V["grievance_ack"], V["grievance_res"]
    out["grievtotal"] = ("what is the longest time from filing a grievance to receiving a decision, counting the acknowledgement and decision periods together",
                         f"Acknowledgement takes up to {a} working days and the decision follows within {rs} working days after that, so up to {a + rs} working days in total.",
                         ["grievance_ack", "grievance_res"])
    fee_id, k = V["id_fee"], r.randint(2, 4)
    out["idtotal"] = (f"what is the total fee for replacing an identity card {k} times",
                      f"Each replacement costs {fee_id} fictional credits, so {k} replacements cost {k * fee_id} fictional credits.",
                      ["id_fee"])
    m, N = V["lab_group"], r.randint(20, 70)
    out["labgroups"] = (f"how many laboratory groups are needed for {N} students",
                        f"A group may include at most {m} students, so {N} students need {math.ceil(N / m)} groups.",
                        ["lab_group"])
    p, N = V["attendance_pct"], r.choice([20, 24, 30, 36, 40, 45, 48, 50, 60])
    need = -(-N * p // 100)
    exact = f"{N * p / 100:.2f}".rstrip("0").rstrip(".")
    out["classes"] = (f"a course has {N} scheduled classes; what is the least number of classes a student must attend to meet the minimum attendance requirement",
                      f"{p} percent of {N} classes is {exact}, so a student must attend at least {need} classes.",
                      ["attendance_pct"])
    return out


# ---- procedure
def proc_list(d, r):
    V = d["_vals"]
    out = {}
    out["lab"] = (r.choice(["what should a student check before using a laboratory independently",
                            "what safety requirement applies to laboratory access"]),
                  f"Laboratory safety training is {V['lab_safety']}.", ["lab_safety"])
    out["grievance"] = (r.choice(["what time limits apply after a student files a grievance",
                                  "how quickly will a grievance be handled from filing to decision"]),
                        f"The grievance is acknowledged within {V['grievance_ack']} working days, and a decision is issued within {V['grievance_res']} working days after acknowledgement.",
                        ["grievance_ack", "grievance_res"])
    a = V["club_advisors"]
    out["club"] = (r.choice(["what does a new club proposal need to include",
                             "what must a student group arrange before proposing a new club"]),
                   f"The proposal requires at least {V['club_members']} founding members and must name {a} faculty advisor{vs(a)}.",
                   ["club_members", "club_advisors"])
    out["refund"] = (r.choice(["what should a student expect when withdrawing before the semester starts and requesting a refund",
                               "how are refunds handled for a withdrawal before the semester begins"]),
                     f"The student receives {V['refund_percent']} percent of the fees paid, and an eligible refund request is processed within {V['refund_days']} days.",
                     ["refund_percent", "refund_days"])
    out["examform"] = (r.choice(["what is the process and deadline for submitting the examination form",
                                 "what must a student do about the examination form before an examination"]),
                       f"Submit the examination form at least {V['exam_form_days']} days before the examination date.",
                       ["exam_form_days"])
    out["registration"] = (r.choice(["in what order do course registration and add/drop happen, and how long is each window",
                                     "what is the timeline for registering for courses and then changing them"]),
                           f"Course registration stays open for {V['registration_days']} days; after it closes, a course may be added or dropped within {V['add_drop_days']} days.",
                           ["registration_days", "add_drop_days"])
    out["leave"] = (r.choice(["what rules apply when a student wants short leave",
                              "what should a student know before applying for short leave"]),
                    f"Short leave may last at most {V['leave_max']} days, and any leave longer than {V['leave_cert']} days requires a medical certificate.",
                    ["leave_max", "leave_cert"])
    out["internship"] = (r.choice(["what does an internship need to satisfy to count and what credit can it earn",
                                   "what are the duration and credit rules for internships"]),
                         f"An internship must last at least {V['internship_weeks']} weeks, and an approved internship earns up to {V['internship_credits']} credits.",
                         ["internship_weeks", "internship_credits"])
    out["hostel"] = (r.choice(["when must hostel residents be inside the gate and until when may guests stay",
                               "what are the evening timing rules for the hostel"]),
                     f"The hostel gate closes at {V['hostel_gate']}, and guests may stay until {V['guest_hours']}.",
                     ["hostel_gate", "guest_hours"])
    n = V["library_renewals"]
    out["library"] = (r.choice(["what is the process for borrowing and renewing a library item",
                                "how does borrowing work, including renewals and overdue charges"]),
                      f"A standard loan lasts {V['library_loan_days']} days, an item may be renewed {n} time{vs(n)}, and an overdue item is charged {V['fine_per_day']} fictional credits per day.",
                      ["library_loan_days", "library_renewals", "fine_per_day"])
    return out


# ---- unanswerable / ambiguous pools
UNANS_GENERAL = [
    ("what is the cafeteria menu on Friday", ["cafeteria", "menu"]),
    ("what is the annual tuition fee", ["tuition"]), ("who is the dean of the school", ["dean"]),
    ("how much does a campus parking permit cost", ["parking"]), ("what is the campus wifi password", ["wifi", "password"]),
    ("what is the dress code for students", ["dress"]), ("when is the convocation ceremony held", ["convocation"]),
    ("what are the opening hours of the sports gym", ["gym"]),
    ("what discount does the campus bookstore offer", ["bookstore"]),
    ("how many alumni events are held each year", ["alumni"]),
    ("what is the monthly hostel room rent", ["rent"]), ("which companies visit for campus placements", ["placement"]),
    ("what is the phone number of the campus health centre", ["phone"]),
    ("what is the policy on keeping pets on campus", ["pets"]), ("what is the winter vacation start date", ["vacation"]),
    ("how many seats are available in the incoming batch", ["seats"]),
    ("what is the stipend for research assistants", ["stipend"]),
    ("what are the visiting hours of the university chapel", ["chapel"]),
    ("what languages are offered as electives", ["elective", "electives"]),
    ("what is the maximum size of the student council", ["council"]),
]
UNANS_NEAR = [
    ("how many library items can a student borrow at the same time", ["at the same time", "simultaneously"]),
    ("what is the late-submission penalty for the examination form", ["penalty"]),
    ("how many guests may one student bring into the hostel", ["bring"]),
    ("how many hours of laboratory access are allowed per week", ["per week"]),
    ("what is the refund percentage after the semester has started", ["after the semester"]),
    ("how many absences are allowed per month", ["absences", "per month"]),
    ("what is the maximum scholarship amount in fictional credits", ["scholarship amount", "maximum scholarship"]),
    ("what is the penalty for missing the add/drop deadline", ["penalty"]),
    ("how many clubs may a student join", ["join"]),
    ("what is the maximum length of an internship in weeks", ["maximum internship", "longest internship"]),
    ("who heads the grievance cell", ["heads"]),
    ("what is the fee for a duplicate examination form", ["duplicate"]),
    ("what is the last bus departure time", ["last bus"]),
    ("how much is the fine for losing a library item", ["losing"]),
]
AMBIG = ["what is the limit", "how many days do I have", "what is the deadline", "what is the fee",
         "how long is the period", "what is the minimum required", "what is the maximum allowed",
         "how many times is it allowed", "what is the required number", "what time is the cutoff", "is it allowed"]
ABSTAIN = ("The {u} {y} handbook does not state this, so it cannot be determined from the supplied document.")
CLARIFY = ("The question is ambiguous because it does not say which limit, deadline, fee or requirement is meant; "
           "please specify the policy area (for example library, hostel, registration or leave).")

FOLLOW = [
    ("library_loan_days", "library_renewals", ["How many times can I renew it?", "And how many renewals am I allowed?"]),
    ("library_loan_days", "fine_per_day", ["What is the fine if I return it late?", "How much do I get charged per day if it is overdue?"]),
    ("grievance_ack", "grievance_res", ["And how long until a decision after that?", "What is the time limit for the decision once it has been acknowledged?"]),
    ("refund_days", "refund_percent", ["What share of the fees is refunded if I withdraw before the semester starts?", "And what percentage do I get back for a pre-semester withdrawal?"]),
    ("club_members", "club_advisors", ["How many faculty advisors does the proposal need?", "And how many advisors must be named?"]),
    ("lab_safety", "lab_group", ["What is the maximum group size there?", "How many students can be in one group?"]),
    ("hostel_gate", "guest_hours", ["Until what time may guests stay?", "And when do visitors have to leave?"]),
    ("registration_days", "add_drop_days", ["After that, how long can I add or drop a course?", "And how long is the add/drop period afterwards?"]),
    ("internship_weeks", "internship_credits", ["How many credits can it earn at most?", "What is the maximum credit for it?"]),
    ("leave_max", "leave_cert", ["After how many days do I need a medical certificate?", "When does a medical certificate become mandatory for it?"]),
    ("scholarship_cgpa", "scholarship_credits", ["And how many credits must I complete each semester?", "What credit load do recipients need?"]),
    ("attendance_pct", "exam_form_days", ["And how early must I submit the examination form?", "What is the examination form deadline relative to the exam?"]),
]
DAY_KEYS = ["exam_form_days", "registration_days", "add_drop_days", "library_loan_days", "refund_days",
            "sports_notice", "leave_max", "grievance_ack", "grievance_res"]


# ---------------------------------------------------------------- per-document records
def doc_records(d):
    r = random.Random(SEED * 7919 + int(d["document_id"][-3:]))
    used, out = set(), []
    V, L = d["_vals"], d["_lines"]
    cnt = Counter()

    def add(s):
        if s["question"] in used:
            return False
        used.add(s["question"])
        out.append(s)
        cnt[s["qtype"]] += 1
        return True

    # follow-ups first (they create their own parent record)
    parent_keys = set()
    for pk, ck, variants in r.sample(FOLLOW, QUOTA["follow_up"]):
        ps = fact_spec(d, r, pk)
        while ps["question"] in used:
            ps = fact_spec(d, r, pk)
        add(ps)
        parent_keys.add(pk)
        hist = [{"role": "user", "content": ps["question"]}, {"role": "assistant", "content": ps["answer"]}]
        add(spec(r.choice(variants), sentence(d, ck), "follow_up", [L[ck]], "lookup", "medium", [pk, ck],
                 history=hist, parent=ps))
    # direct + numerical facts
    for qt, want, comp in (("direct_factual", QUOTA["direct_factual"], 0), ("numerical", QUOTA["numerical"], 4)):
        if qt == "numerical":
            cl = num_list(d, r)
            for k in r.sample(sorted(cl), comp):
                core, ans, keys = cl[k]
                add(spec(ctxq(core, d, r), ans, "numerical", [L[x] for x in keys], "arithmetic", "medium", keys))
        pool = [f["key"] for f in FACTS if f["qtype"] == qt and f["key"] not in parent_keys]
        r.shuffle(pool)
        i = 0
        while cnt[qt] < want:
            add(fact_spec(d, r, pool[i % len(pool)]))
            i += 1
    # conditional
    cl = cond_list(d, r)
    for k in r.sample(sorted(cl), QUOTA["conditional"]):
        core, ans, keys = cl[k]
        add(spec(ctxq(core, d, r), ans, "conditional", [L[x] for x in keys], "threshold", "medium", keys))
    # procedure
    pl = proc_list(d, r)
    for k in r.sample(sorted(pl), QUOTA["procedure"]):
        core, ans, keys = pl[k]
        add(spec(ctxq(core, d, r), ans, "procedure", [L[x] for x in keys], "lookup", "medium", keys))
    # table lookup
    labels = r.sample(sorted(d["_table"]), QUOTA["table_lookup"])
    for lab in labels:
        ln, key, unit_s = d["_table"][lab]
        val = V[key]
        t = r.randrange(4)
        core = [f"what limit is listed for {lab.lower()} in the service summary table",
                f"in the service summary table, what value appears in the '{lab}' row",
                f"what does the service summary table show for {lab.lower()}",
                f"which unit is used for the '{lab}' row of the service summary table"][t]
        ans = (f"The table lists the {lab.lower()} in {unit_s}." if t == 3 else
               f"The service summary table lists {val} {unit_s} for {lab.lower()}.")
        add(spec(ctxq(core, d, r), ans, "table_lookup", [ln], "lookup", "easy", [key]))
    # multi-hop
    allk = [f["key"] for f in FACTS]
    made = 0
    while made < QUOTA["multi_hop"]:
        n = 3 if made == 2 else 2
        ks = r.sample(allk, n)
        if len({FACT[k]["topic"] for k in ks}) < n:
            continue
        labs = [FACT[k]["label"] for k in ks]
        if n == 2:
            core = r.choice([f"what are the {labs[0]} and the {labs[1]}", f"what are both the {labs[0]} and the {labs[1]}",
                             f"what values does the handbook give for the {labs[0]} and the {labs[1]}"])
            ans = cap(frag(d, ks[0])) + ", and " + frag(d, ks[1]) + "."
        else:
            core = f"what are the {labs[0]}, the {labs[1]} and the {labs[2]}"
            ans = cap(frag(d, ks[0])) + ", " + frag(d, ks[1]) + ", and " + frag(d, ks[2]) + "."
        if add(spec(ctxq(core, d, r), ans, "multi_hop", [L[k] for k in ks], "lookup",
                    "hard" if n == 3 else "medium", ks)):
            made += 1
    # comparison
    pairs = [(a, b) for i, a in enumerate(DAY_KEYS) for b in DAY_KEYS[i + 1:]
             if FACT[a]["unit"] == FACT[b]["unit"]]
    for a, b in r.sample(pairs, QUOTA["comparison"]):
        if r.random() < 0.5:
            a, b = b, a
        la, lb, va, vb, u = FACT[a]["label"], FACT[b]["label"], V[a], V[b], FACT[a]["unit"]
        t = r.randrange(3)
        reasoning = "comparison"
        if t == 0:
            core = f"which is longer: the {la} or the {lb}"
            ans = (f"The {la} ({va} {u}) is longer than the {lb} ({vb} {u})." if va > vb else
                   f"The {lb} ({vb} {u}) is longer than the {la} ({va} {u})." if vb > va else
                   f"They are equal: the {la} and the {lb} are both {va} {u}.")
        elif t == 1:
            core = f"is the {la} longer than the {lb}"
            ans = (f"Yes. The {la} is {va} {u} and the {lb} is {vb} {u}." if va > vb else
                   f"No. They are equal at {va} {u}." if va == vb else
                   f"No. The {la} is {va} {u}, which is shorter than the {lb} ({vb} {u}).")
        else:
            core = f"by how many {u} do the {la} and the {lb} differ"
            reasoning = "arithmetic"
            ans = (f"They do not differ; both are {va} {u}." if va == vb else
                   f"They differ by {abs(va - vb)} {u}: the {la if va > vb else lb} ({max(va, vb)} {u}) is longer than the {lb if va > vb else la} ({min(va, vb)} {u}).")
        add(spec(ctxq(core, d, r), ans, "comparison", [L[a], L[b]], reasoning, "medium", [a, b]))
    # unanswerable
    text_l = d["text"].lower()
    for pool, n in ((UNANS_GENERAL, 2), (UNANS_NEAR, 2)):
        done = 0
        for core, kws in r.sample(pool, len(pool)):
            if done == n:
                break
            assert not any(re.search(r"\b" + re.escape(k) + r"\b", text_l) for k in kws), (core, d["document_id"])
            if add(spec(ctxq(core, d, r), ABSTAIN.format(u=d["unit"], y=d["edition"]), "unanswerable", [],
                        "absence", "easy" if pool is UNANS_GENERAL else "medium", [], answerability="unanswerable")):
                done += 1
    # ambiguous
    done = 0
    for core in r.sample(AMBIG, len(AMBIG)):
        if done == QUOTA["ambiguous"]:
            break
        if add(spec(ctxq(core, d, r), CLARIFY, "ambiguous", [], "clarification", "medium", [],
                    answerability="ambiguous")):
            done += 1
    assert len(out) == 50, (d["document_id"], len(out), cnt)
    for t, q in QUOTA.items():
        assert cnt[t] == q, (d["document_id"], t, cnt[t], q)
    r.shuffle(out)
    return out


# ---------------------------------------------------------------- assemble
def locate(d, line):
    start = d["text"].find(line)
    assert start >= 0 and d["text"].count(line) == 1
    end = start + len(line)
    page = next(p["page_number"] for p in d["pages"] if p["start_char"] <= start < p["end_char"])
    chunk = next((c for c in d["chunks"] if c["start_char"] <= start and end <= c["end_char"]), None) \
        or next(c for c in d["chunks"] if c["start_char"] <= start < c["end_char"])
    return start, end, page, chunk["chunk_id"]


def to_record(d, s, qa_id, split):
    ev = []
    for i, line in enumerate(s["evidence"], 1):
        st, en, pg, ch = locate(d, line)
        sec = FACT[s["fact_keys"][min(i - 1, len(s["fact_keys"]) - 1)]]["topic"].replace("_", " ").title() \
            if s["fact_keys"] else ""
        ev.append({"evidence_id": f"EVID_{qa_id}_{i}", "document_id": d["document_id"],
                   "document_title": d["title"], "document_version": "synthetic-v1", "page_number": pg,
                   "section_title": sec, "chunk_id": ch, "start_char": st, "end_char": en, "evidence_text": line})
    ans_type = {"answerable": "grounded", "unanswerable": "abstention", "ambiguous": "clarification"}[s["answerability"]]
    reason = {"grounded": None,
              "abstention": "The synthetic source document does not contain the requested fact.",
              "clarification": "The question does not identify which policy item is meant."}[ans_type]
    topics = list(dict.fromkeys(FACT[k]["topic"] for k in s["fact_keys"]))
    hist = s.get("history", [])
    return {
        "qa_id": qa_id, "question": s["question"], "question_type": s["qtype"], "answerability": s["answerability"],
        "answer": {"text": s["answer"], "answer_type": ans_type, "abstention_reason": reason},
        "evidence": ev,
        "conversation": {"history": hist, "is_follow_up": bool(hist),
                         "parent_qa_id": s["parent"]["_qa_id"] if s.get("parent") else None},
        "metadata": {"institution": INSTITUTION, "synthetic": True, "document_type": "synthetic_policy_handbook",
                     "unit": d["unit"], "edition": d["edition"], "document_id": d["document_id"],
                     "topic": topics[0] if topics else "general", "topics": topics, "fact_keys": s["fact_keys"],
                     "reasoning": s["reasoning"], "difficulty": s["difficulty"],
                     "requires_multiple_evidence": len(ev) > 1,
                     "contains_table": s["qtype"] == "table_lookup", "language": "en",
                     "source_type": "synthetic_benchmark"},
        "review": {"status": "approved_synthetic", "reviewer": "automated_generator",
                   "review_notes": "Synthetic benchmark record; not verified university policy.",
                   "evidence_verified": s["answerability"] == "answerable",
                   "absence_verified": s["answerability"] == "unanswerable",
                   "answer_verified": True},
        "split": split, "dataset_version": VERSION}


def skeleton(q, d):
    q = q.replace(d["unit"], "<UNIT>").replace(str(d["edition"]), "<YEAR>")
    q = re.sub(r"\d{1,2} (January|February|March|April|May|June|July|August|September|October|November|December) \d{4}", "<DATE>", q)
    return re.sub(r"\d[\d,.:]*", "#", q)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")


def main():
    DATA.mkdir(exist_ok=True)
    REPORTS.mkdir(exist_ok=True)
    docs = [build_doc(i) for i in range(len(UNITS) * len(EDITIONS))]
    unit_order = list(range(len(UNITS)))
    random.Random(SEED).shuffle(unit_order)
    split_of_unit = {u: ("train" if i < 28 else "validation" if i < 34 else "test") for i, u in enumerate(unit_order)}
    records, skels, n = [], Counter(), 0
    for d in docs:
        specs = doc_records(d)
        split = split_of_unit[d["_unit_idx"]]
        for s in specs:
            n += 1
            s["_qa_id"] = f"CPQA_{n:06d}"
        for s in specs:
            rec = to_record(d, s, s["_qa_id"], split)
            records.append(rec)
            skels[skeleton(rec["question"], d)] += 1
    assert len(records) == 10000
    qs = [r["question"] for r in records]
    keys = [(r["question"], r["conversation"]["history"][0]["content"] if r["conversation"]["history"] else "")
            for r in records]
    assert len(set(keys)) == len(keys), "duplicate question/history pairs"
    assert all(len(set(q for q, _ in keys if q == x)) for x in ())
    pub_docs = [{k: v for k, v in d.items() if not k.startswith("_")} for d in docs]
    for p in pub_docs:
        p["split"] = split_of_unit[next(d["_unit_idx"] for d in docs if d["document_id"] == p["document_id"])]
    write_jsonl(DATA / "synthetic_documents.jsonl", pub_docs)
    write_jsonl(DATA / "campuspolicyqa_10000.jsonl", records)
    for sp in ("train", "validation", "test"):
        write_jsonl(DATA / f"{sp}.jsonl", [x for x in records if x["split"] == sp])
    stats = {
        "records": len(records), "documents": len(docs), "units": len(UNITS),
        "splits": dict(Counter(x["split"] for x in records)),
        "split_documents": dict(Counter(p["split"] for p in pub_docs)),
        "question_types": dict(Counter(x["question_type"] for x in records)),
        "answerability": dict(Counter(x["answerability"] for x in records)),
        "difficulty": dict(Counter(x["metadata"]["difficulty"] for x in records)),
        "reasoning": dict(Counter(x["metadata"]["reasoning"] for x in records)),
        "unique_questions": len(set(qs)), "unique_question_history_pairs": len(set(keys)), "unique_question_skeletons": len(skels),
        "avg_document_chars": round(sum(len(d["text"]) for d in docs) / len(docs)),
    }
    (REPORTS / "dataset_stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    files = {str(p.relative_to(ROOT)): sha(p) for p in sorted(ROOT.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts and p.name != "dataset_manifest.json"
             and p.suffix in (".py", ".jsonl", ".md") or p.name == "LICENSE"}
    manifest = {"dataset_name": "CampusPolicyQA synthetic benchmark", "version": VERSION, "seed": SEED,
                "synthetic_only": True, "institution": INSTITUTION, **{k: stats[k] for k in ("records", "documents")},
                "split_counts": stats["splits"], "files": files}
    (DATA / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
