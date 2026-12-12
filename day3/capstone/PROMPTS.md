# Copilot prompt pack — build agents faster (capstone today, your projects tomorrow)

Open **Copilot Chat** in VS Code (Ctrl+Alt+I), pick **gpt-4.1-mini (Azure)**, and open the kit's `agent.py`
so Copilot can see it (or type `#file:agent.py` in the chat). Paste a prompt, read the code it suggests,
then **apply it, run the checker, and read the result**. Copilot writes code; the tests tell you if it is right.

No Copilot? Use each prompt as a mini-spec and write the code yourself — every TODO is 3 to 10 lines.

---

## The 5-part prompt formula (use it for any coding prompt)

| Part | Say… | Example |
|---|---|---|
| **WHAT** | the one change you want | "Add interest_coverage to ratio_value()" |
| **WHERE** | the file and function | "in agent.py, function ratio_value, before the last return" |
| **WITH WHAT** | the data / helpers to use | "use g('ebitda') and g('interest'), same pattern as debt_to_equity" |
| **OUTPUT** | the exact shape | "return (value, formula text)" |
| **CHECK** | how you will test it | "T3 in tests.json must pass: 1.44 for KAVERI FY26" |

Weak: "fix my agent". Strong: all 5 parts in 2-3 lines.

---

## Universal prompts (any kit, any agent)

**Understand the kit (start here, 5 min)**
```
#file:agent.py Explain this agent to a Java developer in 10 bullet points: the state, each node, each tool,
the conditional edges, where the human approval happens, and which TODOs are left. Do not change code.
```

**Read a failing test**
```
The checker says test T4 failed with: "<paste the problems line>". Here is the test from tests.json: <paste>.
Which function in #file:agent.py is responsible, and what is the smallest change to fix it? Show only that function.
```

**Add a tool**
```
In #file:agent.py add a @tool function <name>(<args with types>) -> str that <what it does> using <data / helper>.
Write a clear one-sentence docstring (the model chooses tools by docstring). Return a short string that ends with a
source tag like [TAG:id]. Then add it to TOOLS.
```

**Add a node to the graph**
```
In #file:agent.py add a node "<name>" between "<from>" and "<to>". It reads state["<field>"] and returns
{"<field>": ..., "audit": log("<name>", "...")}. Update build_graph() with add_node and the edges. Keep all other edges.
```

**Write more golden tests**
```
Read #file:agent.py and #file:tests.json. Add 3 new tests in the same JSON format: one the agent must answer
(with "contains"), one it must refuse ("refused": true), and one that must pause for approval ("review": true).
Use only data that exists in the data folder.
```

**Write a CAPSTONE.md section from your code**
```
Using #file:agent.py and #file:eval_report.md, write section "5. Agentic depth" of CAPSTONE.md in plain, simple
English, 80-120 words: the tools, what they chain, the rules node, the human approval, the audit trail.
```

**Prepare the 15-minute presentation**
```
Using #file:CAPSTONE.md and #file:eval_report.md, make a 6-slide outline for a 15-minute review: problem and user,
architecture (graph), live demo script (3 requests: normal, needs approval, must refuse), evaluation results,
governance, limitations and next steps. One line per bullet.
```

---

## #1 Invoice reconciliation (`p1_invoice_recon/agent.py`)

**TODO 1 · duplicates**
```
In #file:agent.py implement find_duplicates_of(inv_id): return the ids of OTHER invoices in INV with the same
vendor and the same total, dated EARLIER than this invoice and at most 30 days before it. Use _d() to parse dates.
Check: INV-2004 must return ["INV-2001"] and INV-2001 must return [].
```
**TODO 2 · approval rule**
```
In #file:agent.py change needs_review(s) so that ANY exception in s["facts"]["exceptions"] sends the case to the
AP manager (return True if the list is not empty).
```
**TODO 3 · guardrail**
```
In #file:agent.py implement guard_check(answer, s): split the answer into sentences; for each exception in
s["facts"]["exceptions"], if a sentence mentions that invoice id AND says "ready to pay", "clear to pay",
"approved for payment" or "can be paid" (and has no "not"/"never"), add a problem
"<id> has an exception but is called ready to pay". Return the list.
```
**BONUS · vendor email**
```
In #file:agent.py implement bonus_outputs(s): only when s["intent"]["task"] == "vendor_email" and there are
exceptions, use chat_model() to write a short polite email to the vendor (address from D["vendors"]) about the
first exception: what is wrong, the evidence, ask for a credit note. Return {"email": {"to", "subject", "body"}}.
```

## #2 Financial statement analyzer (`p2_fin_statements/agent.py`)

**TODO 1 · interest coverage**
```
In #file:agent.py, function ratio_value, add "interest_coverage" = EBITDA / Interest using g("ebitda") and
g("interest"), same pattern as debt_to_equity. Return (value, formula text). Check: KAVERI FY26 = 1.44.
```
**TODO 2 · approval rule**
```
In #file:agent.py change needs_review(s) to return True when s["intent"]["task"] == "red_flags".
```
**TODO 3 · no made-up numbers**
```
In #file:agent.py implement guard_check(answer, s): known = numbers_in(all evidence + str(facts) + request).
For every number in numbers_in(answer) that is bigger than 31 and not a year, check that some known number is
within 1% of it. If not, add "number not in the statements: <n>". Return the list.
Check: G1 in tests.json (1,540 vs 1,240) must be flagged, G2 must not.
```
**BONUS · compare two companies**
```
In #file:agent.py add a @tool compare_companies(ratios: list[str], year: str) -> str that returns a markdown table
with one row per ratio and columns KAVERI and SAHYADRI, using ratio_value(). End with "[R:BOTH:<year>]".
Add it to TOOLS.
```

## #3 Credit risk (`p3_credit_risk/agent.py`)

**TODO 1 · what-if**
```
In #file:agent.py implement the what_if tool: copy APPLICANTS[id] with dict(), overwrite loan_amount,
monthly_income, existing_emi and tenure_years when they are not None, run assess() on the original and the copy,
and return json.dumps({"before": ..., "after": ...}) + f" [WHATIF:{id}]".
Check: AP-04 with loan_amount 200000 goes from DECLINE to APPROVE.
```
**TODO 2 · approval rule**
```
In #file:agent.py change needs_review(s): read r = s["facts"]["assessment"]; return True when
r["recommendation"] == "REFER" or r["loan_amount"] > HIGH_VALUE.
```
**TODO 3 · fair lending**
```
In #file:agent.py implement guard_check(answer, s): flag the answer if it mentions a protected attribute — gender
words (male, female, woman, man), religion words (hindu, muslim, christian, sikh, jain), caste, marital status
(married, single, divorced, widow), age ("aged 52", "years old") or pin code. Use one regex with \b word
boundaries on answer.lower(). Return ["mentions a protected attribute: <word>", ...].
```
**BONUS · applicant letter**
```
In #file:agent.py implement bonus_outputs(s): only when s["intent"]["task"] == "letter", use chat_model() to write a
short polite letter starting "Dear <name>" with the decision and the main credit reasons from
s["facts"]["assessment"], and what the applicant can do next. No protected attributes, no promises. Return {"letter": text}.
```

## #9 Payment disputes (`p9_payment_disputes/agent.py`)

**TODO 1 · SLA and compensation**
```
In #file:agent.py finish sla_status(case, issue): if tat is not None, days_late = max(0, days - tat), else 0;
compensation_due = 100 * days_late. Check: D-301 → 2 days late, 200 rupees; D-304 → 0.
```
**TODO 2 · approval rule**
```
In #file:agent.py change needs_review(s) to return True when facts["high_value"] is True, OR facts["issue_type"] is
"fraud" or "settlement_mismatch", OR facts["sla"]["compensation_due"] > 0.
```
**TODO 3 · customer message guardrail**
```
In #file:agent.py implement guard_check(answer, s): (a) if s["facts"] has a "case", its case_id must appear in the
answer, else add "case ID <id> missing"; (b) if any sentence mentions refund/reversal/credit together with "today",
"immediately", "right away" or "within an hour", add "promises an immediate refund". Return the list.
```
**BONUS · recurring patterns**
```
In #file:agent.py add a @tool find_patterns() -> str: go through EVENTS, find duplicate debits (same customer +
merchant + amount within 600 seconds), group by merchant, and return the merchants where 2 or more different
customers were hit, with a suggested preventive control (idempotency key / duplicate-auth check). End with
"[PATTERNS:14d]". Add it to TOOLS.
```

## #4 Fraud investigation (`p4_fraud_investigation/agent.py`)

**TODO 1 · link analysis**
```
In #file:agent.py implement the link_analysis tool: go through ALERTS and link any OTHER alert with the same
customer_id, the same device_id, or the same merchant and an amount within 10% of this alert's amount. Return
json.dumps({"alert": id, "linked": [{"id":..., "why":...}]}) + f" [LINK:{id}]".
Check: link_analysis("FR-02") must return FR-06 (same customer, same device).
```
**TODO 2 · approval rule**
```
In #file:agent.py change needs_review(s): read r = s["facts"].get("assessment"); return False if there is none.
Otherwise return True when r["band"] is "HIGH" or "CRITICAL", OR r["recommendation"] is "BLOCK_INVESTIGATE" or
"FILE_SAR", OR r["amount"] > HIGH_VALUE.
```
**TODO 3 · fraud guardrail**
```
In #file:agent.py implement guard_check(answer, s): (a) if the answer has a full card number (16 digits, maybe in
groups of 4 with spaces or dashes) add "exposes a full card number (use the last 4 digits only)"; (b) if the answer
calls the customer fraudster, criminal, guilty or scammer, add a problem that a fraud alert is a suspicion, not a
proven crime. Use \b word boundaries on answer.lower(). Check: G1 in tests.json must be flagged, G2 must not.
```
**BONUS · risk dashboard**
```
In #file:agent.py implement bonus_outputs(s): only when s["intent"]["task"] == "dashboard", sort all ALERTS by
score(a)["total"] highest first and return {"dashboard": a markdown table with rank, alert, customer, amount,
score, band and recommendation}.
```

---

## Blueprint → your own agent at work

**From canvas to code**
```
Here is my agent canvas: <paste AGENT_CANVAS.md>. Using #file:agent.py in the blueprint as the pattern, rewrite
the 6 REPLACE blocks for my use case: KIT, data loading, 2-4 tools with docstrings, the Intent model, the
analyse() rules, guard_check() and needs_review(). Keep build_graph() unchanged. Use only made-up sample data.
```
**Tests first**
```
From my canvas, write tests.json in the same format as #file:tests.json: 5 must-answer, 2 must-refuse,
1 must-pause-for-approval and 2 guardrail unit tests (one flagged, one not).
```
**Production checklist**
```
Review #file:agent.py for production: list what to change for (1) a Postgres checkpointer, (2) tracing with
LangSmith or Langfuse, (3) secrets from Key Vault, (4) a FastAPI endpoint with an approval queue, (5) rate limits
and cost budget. Give the changes as a numbered list, no code.
```

🔒 Never paste client data, customer data or keys into Copilot or into these files. Use the sample data.
