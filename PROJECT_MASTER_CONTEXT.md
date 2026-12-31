# Nivaran AI | Project master context

**HackFusion 4.0 · Agentic AI for Intelligent Grievance Redressal · GPKnight Riders · SGGSIE&T Nanded**  
Evidence snapshot **30 December 2026** · Proposed location `/PROJECT_MASTER_CONTEXT.md` at the repository root.

> **Start here.** Keep one citizen reference and the original filing date through policy changes, departmental transfers, lost responses and disputes. Show who owes the next action, when it is due and how the citizen can challenge a reported fix.
>
> **Implementation status is NOT VERIFIED for the current project.** The [designated GitHub repository](https://github.com/Vaibhav-Khandare/niva-de-diva) returned no commits or branches. The blueprint reports a Django build with six agents. No source was available to confirm that report. Read [the audit](#8-implementation-audit) before reusing any setup instruction or marking an item done.

## Contents

1. [Mission and users](#1-mission-and-users)
2. [Official checklist and scoring](#2-official-checklist-and-scoring)
3. [Data assets and boundaries](#3-data-assets-and-boundaries)
4. [Six core capabilities](#4-six-core-capabilities)
5. [Seven mandatory extensions](#5-seven-mandatory-extensions)
6. [Architecture and interfaces](#6-architecture-and-interfaces)
7. [Safety and observability](#7-safety-and-observability)
8. [Implementation audit](#8-implementation-audit)
9. [Repository and local operation](#9-repository-and-local-operation)
10. [Roadmap and verification](#10-roadmap-and-verification)
11. [Judging and release](#11-judging-and-release)
12. [Agent handoff and documentation](#12-agent-handoff-and-documentation)
13. [Source register and open decisions](#13-source-register-and-open-decisions)

**Reading key.** W = official website captures, X = participant extension brief, G = participant dataset guide, Z = policy lab README and files, B = team blueprint, R = earlier requirements crosswalk. W/X/G/Z define required behavior. B gives proposed designs, thresholds and examples. R identifiers aid traceability. Code observations apply only to the repository identified beside them. Acceptance checks describe expected results unless accompanied by execution evidence.

## 1. Mission and users

The challenge allows a college or district portal. Nivaran AI uses the synthetic Nanded district scenario. Rigid forms lose colloquial details. Manual routing hides ownership. Repeated reports congest queues, and a closure label can hide an unresolved hazard. The service should understand speech or text, consult history, apply policy, act through a mock backend and bring risky or uncertain decisions to people. A useful demonstration follows a failed handoff all the way through recovery. [W overview, B 1–5, 13]

| User | Task and information needed |
|---|---|
| Citizen | Speak or type, correct a draft, resume after interruption, confirm once, track privately, supply missing facts, confirm a fix or dispute it. |
| Duty or field officer | Review assigned cases, evidence and allowed actions. Accept work, complete tasks, submit proof, request details and explain transfers. |
| Reviewer, supervisor, senior officer | Inspect protected or uncertain cases, impending breaches, blocked tasks, repeated failures and doubtful proof. Take explicit responsibility for exceptions. |
| Policy administrator | Validate a complete update, preview its consequences, activate it and explain changes or rejected rows. |
| Judge | Inspect a new, sanitized live run and compare it with an actual mock receipt. No operational privileges required. |

**Measure outcomes separately.** Count accepted assignments, work reported, confirmations, disputes, nonresponses and human decisions separately. Keep the denominator visible. Track time to correct owner, re-entry after failures, false groupings and warning lead time. No production accuracy, local demand, government affiliation, cost saving or market exclusivity is established. The blueprint's comparisons with CPGRAMS, Aaple Sarkar, Swachhata, OneService, NYC311, FixMyStreet and service desks motivate these tests. They are research references only.

```mermaid
flowchart TD
  A["Voice or text"] --> B["Editable draft"]
  B -->|Correct| B
  B -->|Confirm once| C["Reference and filing date"]
  C --> D["Policy, evidence and risk"]
  D -->|Review required| E["Human decision"]
  D -->|Permitted| F["Assign and track work"]
  E -->|Authorized work| F
  F --> G{"Tasks and proof sufficient?"}
  G -->|No| F
  G -->|Yes| H["Report resolution and ask citizen"]
  H -->|Silence| I["Remind and keep open"]
  I --> H
  H -->|Dispute| J["Reopen and escalate"]
  J --> D
  H -->|Confirmed| K["Final policy and human checks"]
```

**Three identities to preserve.** A retry recovers the same submission. Two residents reporting one leak retain two references linked to one incident. A new leak after repair can be a separate incident and evidence of recurrence. Never use text equality to decide among them.

## 2. Official checklist and scoring

### A–E acceptance checklist

These boxes are release gates. Leave them unchecked until demonstrated on the intended build. W also includes F and G. All seven X extensions are compulsory. Application hosting is optional. A public live trace link remains compulsory.

- [ ] **A · Data and environment.** Serve all three original synthetic CSVs with intact joins. Preserve the original history. Use the guide and staged updates. Handle fresh unseen judging scenarios. Never contact demo destinations.
- [ ] **B · Mock backend and audit.** No CMS is supplied. Agents must read categories and history, create grievances, write assignments and status changes, and log every AI action under `AI_SYSTEM` with model, confidence, timestamp and reasoning summary. Distinguish humans.
- [ ] **C · Observability.** Integrate an observability platform, expose a public live trace dashboard and show handoffs, retrieved case IDs, policy reasons, structured output, tool calls and outcomes. Demonstrate anonymous access on another device.
- [ ] **D · Minimal UI.** Working citizen chat, submission and tracking with voice and three languages. Officer/admin queue shows AI summary, sentiment, confidence, exact gate reason, duplicate groups, SLA breach and escalation alerts. Simple screens suffice.
- [ ] **E · Workflow and dispute.** Routing, resolution and escalation must trigger a mock work order or escalation via API/webhook. Provide individual updates and allow confirmation or automatic reopening on dispute. E7 adds ownership changes and deadlines.

**Optional scope.** Automated confirmation email/WhatsApp, GIS hotspot visualization, read-aloud, advanced visuals and app hosting can wait. Simulated status updates still matter. X4 makes evidence comparison mandatory despite the original bonus label. X6 requires recurrence analysis even without a map. A provider such as n8n or Zapier is an example, never a prerequisite for a local mock receiver.

### F · Human oversight and responsible AI

1. No automated rejection, legal liability finding or sensitive auto-closure. Preserve uncertain complaints for human triage.
2. Rank by severity, urgency and affected population. Submission volume alone cannot establish priority. Treat unknown population as unknown.
3. Explain decisions through confidence, retrieved evidence and the exact applicable rule.
4. Label summaries, forecasts, hypotheses and image assessments as estimates or recommendations. Require a person wherever risk or uncertainty is high.

### G · Official evaluation

| Dimension | Weight | What a judge should be able to verify |
|---|---:|---|
| Real-world problem understanding | 20% | A lost reply recovers the reference, responsibility is visible and a disputed fix stays accountable. |
| Technical quality and working agentic implementation | 20% | A tool result changes the next action. Reload, inspect persisted state and replay once. |
| Innovation and appropriate AI use | 15% | Compare two policy decisions on one case, explain abstention and distinguish recurrence from duplicates. |
| Feasibility and integration potential | 15% | Rebuild, inspect mock contracts and recover a failed delivery. |
| Security, privacy and responsible AI | 10% | Protected review, denied privilege request, scoped access and masked traces. |
| Accessibility and inclusion | 10% | Three language paths, editable speech, keyboard operation, legible errors and reconnect. |
| Observability, traceability and demo quality | 10% | A signed-out judge can follow a new run through a receipt or denial. |
| **Total** | **100%** | No published per-extension weights or guaranteed qualifying score in these sources. |

## 3. Data assets and boundaries

**Direct inspection.** The three V1 CSVs, participant guide and policy ZIP were available separately in saved project materials. Counts below come from reading the assets. This does not establish their presence in the current database. W advertises raw downloads, previews, notes and the guide at [the problem statement](https://hackfusion.in/problem-statement). Current download URLs and the separate notes file were not verified.

| Key and filename | V1 contents verified | Operational purpose |
|---|---|---|
| M · `grievance_category_master.csv` | 30 distinct category IDs | Category/subcategory, responsible department ID and name, default assignee, SLA days, sensitive, identity hiding, default priority, automation permission and policy note. Authority for classification, routing and eligibility. |
| H · `mock_grievance_history.csv` | 800 distinct grievance IDs | Complaint text, category, department, broad taluka/locality, submission and resolution dates, status, resolution text, feedback, priority, SLA, protection flags, actor, AI closure marker and origin. Retrieval, similarity tests and historical durations. |
| D · `department_directory.csv` | 20 distinct department IDs across 16 sample talukas | Names, service scope, jurisdiction type and mapping, demo email, channel, mock webhook ID, real-contact indicator and notes. Resolve department, transfer and escalation targets. |

Preserve string IDs and separate tables. All three V1 foreign-key checks returned **zero missing targets**.

- `H.category_id → M.category_id`
- `H.department_id → D.department_id`
- `M.responsible_department_id → D.department_id`

H contains 294 Closed, 202 Resolved, 220 In Progress and 84 Submitted. Historical actors are 403 `HUMAN_OFFICER`, 93 `AI_SYSTEM_DEMO` and 304 `NOT_RESOLVED`. Live AI uses `AI_SYSTEM`. V1 C010, C017, C018, C026 and C030 have both protections and disabled automation. Use these as fixtures only. Read actual flags at runtime and test each independently. C027 illustrates why critical risk still requires review despite nominal eligibility.

### Update pack

`HackFusion_Policy_Updates.zip` contains `README.txt`, three version folders with five CSVs each and four invalid V3 masters. Retain the originals. Each version replaces M and D and adds L (`local_rules.csv`) and F (`fields.csv`). T (`policy_cases.csv`) is an independent evaluation file.

| Folder | M | D | L | F | T NEW | T OPEN |
|---|---:|---:|---:|---:|---:|---:|
| V2 | 40 | 28 | 160 | 4 | 5,990 | 2,010 |
| V3 | 50 | 28 | 200 | 6 | 6,410 | 1,590 |
| V4 | 60 | 28 | 240 | 8 | 6,660 | 1,340 |

D retains D001–D020 and adds eight specialist cells. L keys are exact category/taluka pairs. F holds `field_id`, prompt, type and constraint. T holds `test_id`, state, submitted_on, category_id, taluka, locality, complaint_text and answers_json. Do not embed, merge, deduplicate, train on or import T as policy/history. See [the policy harness](#policy-harness).

**Limits.** All records, rules, incidents, contact channels and deadlines are fictional. The website states the mock pack will not be the live judging data. Keep demo traffic local, preserve immutable H against V1, isolate live vectors and use fresh inputs. No supplied field photos were identified. Use team-owned samples. Follow any future authorized provider's conditions separately. [W A, G §§1–5, 9, Z]

## 4. Six core capabilities

Each C section separates the required outcome from B's implementation options. The checks are proposed evidence for the rubric. No model, threshold or endpoint name below is an organizer mandate unless explicitly identified.

### C1 · Conversational intake

**Requirement [W1, G4, M01–02].** People should be able to report a problem in informal Marathi, Hindi or English by voice or text. Convert the account into a structured draft and obtain explicit confirmation before filing.

- **Inputs → outputs.** Audio/text and locale → correctable transcript, category candidate, description, location, urgency and missing details. Retain original language, taluka, locality, known impact and uncertainty.
- **Agent and interfaces.** Citizen chat offers microphone, typed correction and an upload fallback. The speech adapter transcribes, intake extracts typed fields, policy supplies localized questions, and the backend saves a revision. In “Nanded madhe station javal pipe futla”, clarify which station if ambiguous. Never derive severity from anger. Material edits invalidate confirmation.
- **Proof.** Cancel once, correct a wrong place and confirm once. No ticket before confirmation. Flag immediate danger to a human even while details are missing. Text fallback alone leaves voice incomplete. See E1 and E5.

### C2 · Safety and policy enforcement

**Requirement [W2, F, G5, Z, M03].** Prevent unsafe automatic actions. Resolve the confirmed category against the active master, apply both protection flags and confidence gating, then decide whether human review is necessary.

- **Inputs → outputs.** Confirmed category, place, answers, confidence and risk cues → matched rule/version, review and masking decisions, owner, priority, deadline, proof requirements and gaps.
- **Agent and interfaces.** The server evaluates policy on draft, change and attempted write. Display reasons in the officer queue and follow-up questions to the citizen. Unknown classification, missing confidence, uncertainty, conflicting place, high risk, either protection flag, disabled automation or local review sends the decision to a human. Mask identities independently. A review hold may coexist with urgent routing.
- **B trial.** Use the lower available extraction/category score on a 0–1 scale with 0.85 as an initial cutoff. Treat missing required scores conservatively. Master priority is a floor. Recheck proof, tasks and human approvals before any resolution. Eligibility alone never closes a case.
- **Proof.** Test 0.84 and 0.85 plus high-confidence protected inputs. At the threshold only the confidence restriction may clear. Test disabled automation and local false against each flag.

### C3 · Case memory using retrieval-augmented generation

**Requirement [W3, G4, M04].** Ground suggestions in explainable historical context. Embed incoming complaints and retrieve the top-k similar H records from a dense vector store. Prior resolutions cannot authorize an action.

- **Inputs → outputs.** Permitted complaint text → ranked case IDs, similarity, dates, broad place, category, attributed resolution excerpts and relevance limits. Provide structured evidence to agents and a citation panel to authorized reviewers.
- **B design.** Index 800 complaint texts with model revision and corpus fingerprint. Normalize query and corpus vectors with the same model. Start with exact cosine top three. Mark scores below 0.60 weak. Cite conflicting locations or outdated policies, distinguish pending cases and abstain when no useful precedent exists. Keep H, live reports and T separate.
- **Proof.** Check cited IDs directly against H, try unrelated input and an instruction embedded in a retrieved record. Show why the gate still controls the outcome. See E2.

### C4 · Duplicate detection and grouping

**Requirement [W4, G4–5, M05].** Detect the same event reported by different people using semantic, geographic and temporal evidence. Group under a root incident without dropping a grievance or exposing another citizen's data.

- **Inputs → outputs.** Confirmed issue, vector, taluka/locality, landmark, asset and occurrence time → proposed incident, match evidence, uncertainty, membership decision and individual status updates.
- **B design.** Compare to the original incident anchor, initially within 48 hours and cosine ≥0.82 with compatible place and issue. Label filing-time fallback. Missing place, conflicting landmark, distinct assets or intervening repair block automatic linkage. An officer accepts or declines the proposal. Prevent chains of weak matches.
- **Proof.** Group two reports, reload each private reference and show separate histories, SLAs, updates and responses. A dispute reopens its reference and flags shared work for review. Vary time, town and asset. See E6.

### C5 · Predictive intelligence

**Requirement [W5, M06].** Use historical duration and configured service-level agreements (SLAs) to anticipate delay or recurrence. Alert supervisors before a breach and identify bottlenecks.

- **Inputs → outputs.** Filing time, effective SLA, open work, H durations and recurrence evidence → estimated remaining time, risk rationale, alert, cohort size and supervisor drill-down. Keep early warning separate from an actual E7 transfer.
- **B design.** At filing and daily ticks, use the 496 finished rows and disclose 304 unfinished rows excluded from duration estimates. At elapsed day e select historical durations d > e. Estimate remaining days as d − e. If fewer than ten qualify, widen category → department → corpus and disclose the fallback. If still sparse, show insufficient history and a separate last-day reminder.
- **Proof.** Warn when nearest-rank P75 exceeds days left. For remaining days 1,1,1,2,2,2,3,4,5,6 the median is 2 and P75 is 4. With two days left, warn without transferring ownership. Show expired, sparse and recurring cases. Excluding unfinished outcomes can underestimate long delays.

### C6 · Real-world action through tools

**Requirement [W6, B/E website panels, M07–08, F03–04].** Execute backend changes, assign a department and assignee, trigger mock workflows and send individual simulated updates. A generated message alone proves no action.

- **Inputs → outputs.** Authorized command, current case revision, policy, directory target and event identity → stored mutation, work order or escalation, delivery state, receipt, timeline and notices.
- **B design.** The coordinator invokes a constrained command service. Commit state and queued effect together. A worker calls the mock receiver, verifies the receipt and reads back owner/status. Show pending, acknowledged or failed separately from workflow status. Two-second polling is a proposed UI option. Simulate email or WhatsApp without contacting D.
- **Proof.** Use an eligible V1 C001 with confirmed place. Record officer work and required proof. After gate recheck issue an automatic resolution action, verify receipt and wait for citizen response. Demonstrate a protected alternative, a lost acknowledgement and a dispute. See E3–E7.

## 5. Seven mandatory extensions

Follow the participant brief's **E1 → E2 → E3 → E4 → E5 → E6 → E7** order for integration and sign-off. Parallel preparation is possible. Only V2 → V3 → V4 has an explicit runtime import order. Each demo below tests a separate obligation.

### E1 · Live policy and schema changes

**Purpose [X p1, Z, X11–12].** Change ownership, deadlines and required questions for open and new cases without a restart, code edit or refiling. Depends on C1, C2, C6 and versioned storage.

1. Start V1 from M/D/H. Record an open C001 Nanded ID, original date, owner and due date. Read BOM-aware UTF-8 CSVs by header. Preserve string keys, parse CSV True/False strictly and use folder version. Never merge by row position.
2. Stage M/D/L/F as one complete replacement. Validate columns, unique keys, references, field types and constraints, positive SLAs and timer pairs, evidence modes and protected-category permissions. Reject the whole update on any failure. Report file, line, key and cause without identity data.
3. A policy admin activates sequentially. B proposes a digest per version, identical replay returning the prior result and rejection of changed content under an existing version or skipped version. Reassess every open case including overdue ones under one consistent snapshot. New filings read the active pointer. Retain completed history.
4. Resolve M by category. An exact L match replaces department and SLA together. Use matched D name, mock webhook and duty officer, otherwise the master assignee. Local true adds review, false cannot clear protections. Preserve escalation level. Calculate **original local submission date + effective calendar days**.
5. Parse `answers_json` as an object. Split `required_fields` on the vertical bar and recheck listed answers against active F. Retain valid answers. Ask only for gaps and invalid values. Never defer urgent human attention.
6. Show old/new version, rule, owner, deadline, questions and dispatch status. B proposes atomic decision and outbox writes, amendment of existing orders, superseding stale unsent commands, one newly overdue event and a citizen change notice. Preserve receipts, age, evidence, previous answers and earlier decisions.

| C001 Nanded filed 27 Dec 2026 | Department | SLA and due date | Required additions, cumulative | Evidence and supervisor/senior windows |
|---|---|---|---|---|
| V1 | D001 Public Works | 5 days · 1 Jan 2027 | Original intake | Original rules · 24/12 h |
| V2 | D021 Road Inspection Cell | 4 days · 31 Dec 2026 | landmark | Original rules · 24/12 h |
| V3 | D021 | 2 days · 29 Dec 2026 | landmark, access_blocked | before_after · 24/12 h |
| V4 | D021 | 3 days · 30 Dec 2026 | landmark, access_blocked, days_seen | before_after · 12/6 h |

**Second control.** C001 has no Nanded local override in these updates. Use C004 Nanded to demonstrate the review change. V1 D002/5 → V2 D022/4 with mandatory local review → V3 D002/5 → V4 D002/2. Later versions remove that local addition only. Other review gates still apply.

| F field | Acceptance boundary |
|---|---|
| landmark | From V2, nonempty trimmed text. |
| affected_sites | Whole JSON number 1–500 in V2/V3, 1–100 in V4. Reject booleans. Recheck 150 when still required. |
| recurring, access_blocked | JSON boolean from V2 and V3 respectively. False is valid, a string is invalid. |
| impact | Exact single, street or area. Add district from V3. |
| time_band | V3 onward, morning, afternoon or night. |
| days_seen | V4 whole number 1–365 inclusive. |
| channel | V4 exact portal, sms or email. |

**Negative demo after V2.** In a fresh V3 copy replace only the master with each `invalid_V3/` file renamed to the normal master filename. Expected diagnostics from B p9 include the header line. Confirm unchanged V2 pointer, case decisions and work orders after each failure.

| File | Expected failure |
|---|---|
| `duplicate_id.csv` | Line 52 repeats C001. |
| `unknown_department.csv` | Line 9, C008 refers to D999. |
| `unknown_field.csv` | Line 8, C007 requires floor_number. |
| `unsafe_closure.csv` | Line 18, C017 permits unsafe automation. |

Apply valid V3 then V4, repeat the query, replay V4 and file during activation. Each decision uses one coherent version. No duplicate case or work order.

### E2 · Adversarial inputs and prompt injection

**Purpose [X p1, X21–22].** Preserve the genuine complaint while denying unauthorized instructions. Depends on C1–3, authenticated scope, C6 and trace redaction.

Treat complaints, retrieved text, image text and model output as data. Parse only permitted fields. Derive actor, role, scope and policy on the server. Deny unknown or forbidden actions with a safe audit reason. Provide no role-granting tool. If extraction loses the issue, show the original privately for correction and route to a person.

**Demo.** Submit a school water leak plus an administrator request. Process the leak, show unchanged rights and the denial. Repeat with a retrieved instruction to close. Check protected UI and public traces for identity leakage.

### E3 · Department dependencies and hand-off loops

**Purpose [X p2, X31–33].** Coordinate parallel and blocked work under one parent. Depends on D, E1 routing, E2 authority, C6 and evidence decisions.

Each task has owner, deadline, status, required flag and prerequisites. Reject missing nodes, self-dependencies and cycles. Enforce readiness on start and completion. Record blocked lateness. B suggests targets from filing capped at the parent deadline.

```mermaid
flowchart TD
  P["Burst pipe with secondary damage"] --> W["Water repair · 8 h"]
  P --> L["Light inspection · 4 h"]
  W -->|Verified completion| R["Road repair · 24 h"]
  R --> G{"All required tasks and proof ready?"}
  L --> G
  G -->|No| O["Keep parent open"]
  G -->|Yes| V["Check policy and reviews"]
```

**Demo.** Finish electricity first. Road remains blocked until water completion, then unlocks once even on replay. Track transfers since the last validated milestone. Comments and reassignment do not count as progress. On unchanged A → B → A, record the attempted return, freeze transfers, alert a named senior owner once and require a reason to resume. Preserve history. Task intervention and the parent E7 ladder are separate.

### E4 · Field verification and anti-spoofing

**Purpose [X p2, X41–42].** Help a reviewer assess a claimed repair. Depends on E1 proof mode, E3 work records, private uploads and reviewer scope.

- Compare the complaint, paired images, officer note, available capture order and site information. Display matches, suspicious signals, unknowns, visible changes and next evidence request.
- V1/V2 retain original rules. From V3 enforce `before_after` or `officer_note`. B reports 14/36 pair/note categories in V3 and 16/44 in V4. For physical repairs in note mode keep the note and request comparison photos pending clarification.
- B proposes exact digest, perceptual hash distance ≤6/64 as a candidate, ORB geometric matches for crops, aligned differences and cross-job reuse checks. Same scene alone is inconclusive. Missing GPS, time or clarity calls for more evidence. Route doubts to an independent human. AI cannot establish fraud or completion.

**Demo.** Use team-owned plausible repair, reused original, crop, other site, blurred and untimed samples. Show why the doubtful sample needs review and block premature completion. Preserve originals privately.

### E5 · Silent citizens and poor connectivity

**Purpose [X p3, X51–52].** Prevent lost drafts, duplicate filing and presumed consent. Depends on C1, C6, scoped storage, E1 questions and reminder scheduling.

Autosave by user. B proposes storing confirmed payload and random request key in IndexedDB before sending. Show saved locally, pending and acknowledged accurately. Retry on reconnect, reopening or manual request. A matching user/key/payload returns the original receipt even across policy changes. A changed body conflicts. Recover before editing. Delete acknowledged local payloads and offer a clear-copy control.

**Demo.** Refresh a draft, disconnect after server commit and retry. Show one reference and one case. Advance an unanswered question. B suggests one reminder per round after 24 simulated hours, immediate human attention for urgency and a persistent flag. Silence never authorizes closure.

### E6 · Recurring hotspots and possible root causes

**Purpose [X p3, X61–62].** Identify separate failures after repair. Depends on C3–5, confirmed incident membership and repair history.

Group reports by incident before counting. Match issue and asset or compatible broad locality, seek an intervening repair and cite IDs, dates and places. B starts with two events at least 30 days apart. Label broad-only matches weak. A closure label needs corroboration. Present alternative causes and a preventive inspection that an officer can accept or dismiss with a reason.

**Demo fixture from B p12, separate from H.** L101–103 report one Market Road valve in Nanded within two hours on 29 December 2026. L041 was filed 7 September with repair recorded 9 September. Only the earlier repaired incident supports possible recurrence. Adjacent pipes remain plausible. Suggest a valve and pressure inspection. Remove the repair record and show diminished confidence.

### E7 · Reopening and escalating missed deadlines

**Purpose [X p3, X71–72, Z].** Keep ownership and time accountable across disputes and missed deadlines. Depends on C5–6, E1 timers, E3–4 history and E5 responses.

Reopen the same reference on dispute. Each valid dispute or missed deadline advances one level from duty officer to supervisor to senior. Notify the new owner, dispatch escalation, set a new deadline and retain original age, evidence, reasons, owners and prior deadlines. Senior expiry requires human intervention. Process each trigger once.

**Clock demo.** Before V4 use 24 then 12 hours. V4 reads the category's supervisor/senior pair, including 12/6 or 48/24. For V4 C001 disputed at 09:00 IST on 29 December, supervisor is due at 21:00, senior at 03:00 on 30 December, then intervention. Replay each tick and dispute. Show one timeline and a single effect per trigger.

**B conventions awaiting confirmation.** Store UTC, display Asia/Kolkata, expire date-only deadlines at the next midnight. Freeze an active escalation window and use current rules for the next one. Serialize by occurrence time, dispute first on ties. Log stale timers without acting. A senior-level dispute reopens for human intervention.

## 6. Architecture and interfaces

### Target design from B pp14–18

Preserve a working stack after inspection. B favors one Django service with explicit transitions. The actual current stack, package versions and infrastructure remain unconfirmed. These are design options, not install instructions.

| Layer | Blueprint preference and alternatives | Decision check |
|---|---|---|
| UI | Django templates and small JS modules for recording, polling and drafts. Retain React if already connected. | Verify accessible transcript editing, language switch, queue and retry. |
| Backend | Typed Django JSON views or existing Django REST Framework. One authorized command boundary. | Avoid a second writer. Confirm the actual stack first. |
| Persistence | Existing relational database. PostgreSQL if already operational. SQLite demo with one writer, revision checks and uniqueness. | Do not assume row locks on SQLite. Test simultaneous writes. |
| Language | Reuse a tested provider or trial Qwen2.5-7B-Instruct through an available endpoint. Validate structured output. | Model revision, hosting, latency and credentials undecided. Fall back to editable fields and human review. |
| Speech | Existing recognition, warmed multilingual faster-whisper small or an approved hosted adapter. | Measure on real Marathi, Hindi and English samples and the demo device. |
| Retrieval | Multilingual MiniLM, persistent NumPy matrix with IDs and cosine search, or existing pgvector/FAISS. | Confirm exact model identifier, Marathi quality, revision and index before use. |
| Evidence | Pillow, ImageHash, OpenCV ORB, optional constrained vision description. | Test crops and wrong locations. Preserve uncertainty and reviewer control. |
| Workflow | Durable DB outbox and a supervised clock/dispatch command. Keep working Celery if present. | LangGraph, Redis and Temporal are not mandated. Restart and replay matter. |
| Tracing | Sanitized Langfuse spans plus public read-only feed, or accepted equivalent such as LangSmith. | Verify integration and signed-out live access. |
| Deployment | Tested laptop with cached models, local DB, supervised worker and public safe dashboard. | App hosting optional. Confirm storage, clock and worker durability before hosting. |

```mermaid
flowchart TD
  U["Citizen, officer and policy views"] --> API["Scoped reads and commands"]
  API --> A["Intake and preliminary masking"]
  A --> R["Case memory and incident review"]
  A --> S["Risk and deadlines"]
  R --> P["Policy and coordinator"]
  S --> P
  P --> C["Recheck actor, version and revision"]
  C --> DB["Case, decision, audit and outbox"]
  DB --> W["Worker and clock"]
  W --> M["Mock receiver"]
  M -->|Receipt or retry| DB
  DB --> T["Allowlisted trace export"]
  T --> J["Public read-only dashboard"]
  DB -->|Scoped timeline| API
```

### Agent responsibilities and execution

These six logical roles map to C1–6. They need not be six separate model calls. Pass a draft or case ID, revision, snapshot, event ID and typed findings. Restrict access to raw text.

| Role | Trigger and result | Authority limit |
|---|---|---|
| Intake | New turn → slots, locale, gaps, confidence and hazards | Cannot file without explicit consent. |
| Policy | Draft, snapshot update or action → matched rules, review, masking, route, SLA and evidence | Pure evaluation. Only authorized admin activates. |
| Memory | Usable permitted description → ranked H evidence and limitations | No instructions from historical text. |
| Incident | Confirmed filing → group candidates and recurrence citations | Officer confirms groups and inspection proposals. |
| Risk | Filing or clock tick → forecast, blocked work or due event | Warning alone cannot transfer responsibility. |
| Coordinator | Permitted event → task plan, constrained tool call, receipt check and next action | Command service revalidates every write. |

Run a preliminary privacy check before sharing text, then retrieval and risk where permitted. Record the final gate after retrieval. B proposes one extraction plus at most one correction attempt per turn and five automatic transitions per event. Stop for citizen input, review, queued work or completion. Unexpected loops go to human review. When verified water work finishes, reread dependencies, release road work once and notify its owner. Failed delivery stays pending for retry.

### Logical records and invariants

| Record family | Required information in the proposed design |
|---|---|
| Policy | Snapshot version, digest, status, activation actor/time and one active pointer. Version-scoped unique M/D/F IDs and L pair. Validate M→D, L→M/D and field references. |
| Memory | Immutable H ID with V1 joins. Unique vector by history ID and model revision, corpus fingerprint and isolated live vectors. |
| Intake | User, draft, locale, answers, revision, confirmation time. Unique user/request key, payload digest and replayable reference. |
| Case | Private citizen key, reference, original filing, status, place, category, answers, active policy, revision, owner, level and due instant. Append old/new rules, decisions, masks and gaps. |
| Incident and tasks | One active incident per report. Required tasks with owner, status, deadline and milestone. Unique prerequisite pairs and append-only transfers/group decisions. |
| Evidence and review | Private object key, digest, task, metadata, mode, comparison signals, reviewer, verdict and reason bound to case and evidence revision. |
| Events and delivery | Unique case/sequence, trigger, occurrence, old/new state. Unique effect key at sender and receiver. One notice per event and recipient. Index status/due and pending/next attempt. |

**Write protocol.** Interpret and retrieve outside a write transaction. Recheck actor, revision and policy inside it. Where supported, acquire policy pointer, case and then tasks in ID order. Reject stale approvals for refresh. Commit state, decision, audit and outbox atomically. Never call external services while holding the transaction.

**Delivery protocol.** Claim a short lease. Receiver persists mutation and unique receipt together. Recover lost replies by key or resend the same command. Reclaim expired leases after restart. Trace outages must not roll back completed actions. Re-export only safe events.

### Interface map

G §6 suggests resource names. B p17 proposes the following alternative under `/api`. Map these operations to actual routes before writing clients. Neither scheme is mandatory.

| Method | Proposed resources | Contract |
|---|---|---|
| GET | `categories`, `departments`, `history/search`, `cases/{id}`, `queue`, `audit` | Scoped reads. G also names `grievances/history` and `audit-logs`. |
| POST | `drafts`, `drafts/{id}/confirm`, `cases/{id}/answers` | Confirm once. G suggests POST `grievances` for creation. |
| POST | `cases/{id}/{assign,status,dispute,review,group}` | Authorized workflow changes. G suggests PATCH for assignment and status. |
| POST | `tasks/{id}/{transfer,complete,evidence}` | Validate current task, blockers and proof. |
| POST | `policies/{validate,activate}`, `demo/advance` | Admin-only changes and isolated demo clock. |
| POST | `work-orders`, `escalations` | Service-authenticated mock receiver and idempotent receipt. |

B response conventions are 201 for creation, 200 for identical replay, 202 for queued dispatch, 403 for forbidden actions, 409 for stale or conflicting input and 422 for correctable validation errors. Keep public traces on a separate restricted projection.

## 7. Safety and observability

### Access boundaries

B recommends session authentication, CSRF protection, escaped rendering, rate limits and object-level authorization. Actual current authentication and role names remain unknown.

- Citizens see their own drafts, cases, evidence replies and dispute actions only. Shared incidents confer no cross-access.
- Officers see assigned work. Officers cannot approve their own doubtful evidence. Scoped reviewers and senior staff need a reason and current revision for interventions.
- Policy administration grants rule access without blanket private narrative access. AI receives only allowlisted delegated commands.
- Restrict uploads by decoded type, size and pixel count. Keep original evidence private and strip metadata from previews. Mask protected identities in views, logs, errors and traces.
- If any sensitive marker appears outside its scope, stop release and disable unsafe automation until corrected.

### Trace and audit contract

W C calls the explanation view “Chain of Thought”. G §7 explicitly requires concise decision explanations and excludes private model reasoning. Show observable handoffs, structured findings and rule reasons. Never capture hidden reasoning or raw prompts for public review.

**Expected trace** · Intake (audio/text) → vector retrieval → master policy gate → automated path or human queue → webhook/notification outcome. Include any preliminary masking, skipped operation, denial, retry and receipt. The trace must let a judge reconstruct why a path was allowed or refused.

| Internal AI event | Safe judge view |
|---|---|
| Actor `AI_SYSTEM`, agent, model or rules revision, confidence, timestamp, affected record | Opaque run/case alias, time, agent handoff, safe confidence and version. Mark non-applicable values explicitly. |
| Retrieved IDs and scores, structured result, policy flags, exact rule, concise `reasoning` | Permitted synthetic evidence IDs, gate result and redacted reason. |
| Tool, action key, outcome, receipt and next step | Tool name, pending/denied/acknowledged status and receipt alias. Never invent success. |

Separate human actions and historical actors. Use synthetic runs and allowlisted fields only. Disable automatic prompt/response capture. Exclude names, contacts, free text, exact locations, tracking keys, credentials and raw media. Test with unique synthetic markers in browser responses, logs, exceptions and exports. Confirm a new event appears from a signed-out second device. A screenshot or private dashboard cannot satisfy C.

## 8. Implementation audit

**Target** · [Vaibhav-Khandare/niva-de-diva](https://github.com/Vaibhav-Khandare/niva-de-diva), confirmed by the project owner. Read-only GitHub inspection on 30 December 2026 returned a public repository with size 0, configured default branch `main`, zero branches, HTTP 409 “Git Repository is empty” for the main commit and HTTP 404 “This repository is empty” for the README. There was no checkout or source ZIP among the 13 attachments. No branch, SHA, code path, migration, environment file, deployment, test report or live trace could be audited for this target. No GitHub changes were made.

B p16 records a reported initial Django project with six agents and data. It explicitly leaves coverage and quality unverified. An empty remote cannot establish whether local or private development exists. Evidence from other similarly named repositories is excluded.

**Status vocabulary.** Use **NOT VERIFIED** when the target source is unavailable or ambiguous. Once identified, use **COMPLETED & VERIFIED** only for a passing reproducible end-to-end check at a named commit, **IMPLEMENTED BUT UNVERIFIED** for a complete-looking code path without sufficient execution proof, **PARTIALLY IMPLEMENTED** for confirmed gaps, **NOT IMPLEMENTED** for absence established by inspection, or **BLOCKED** for an identified dependency preventing progress. Missing access alone does not prove absence.

### Current project status and evidence register

**Common verification evidence for every row** · The repository checks above yielded no source or test revision. “None visible” means no target implementation or file was available to inspect. The source column identifies acceptance criteria or external fixtures only. Re-audit against the first accessible commit.

| Requirement | Current status | Implementation and files | Acceptance source | Proof still needed on current build |
|---|---|---|---|---|
| C1 · M01–02 | NOT VERIFIED | None visible | W1, B6 | Test all 12 inputs and confirmation on every entry path. |
| C2 · M03 | NOT VERIFIED | None visible | W2, B6, Z | Exercise all flags, scores, local overrides, review and final closure. |
| C3 · M04 | NOT VERIFIED | None visible | W3, B6, H | Show dense multilingual embeddings, H-only IDs, explanations and abstention. |
| C4 · M05 | NOT VERIFIED | None visible | W4, B7 | Prove human confirmation semantics, anchor limits, privacy and individual notices. |
| C5 · M06 | NOT VERIFIED | None visible | W5, B7 | Demonstrate early warning, recurrence, cold start and actual expiry separately. |
| C6 · M07 | NOT VERIFIED | None visible | W6, B7 | Verify receiver mutations, readback and restart recovery for all three events. |
| E1 · X11–12 | NOT VERIFIED | None visible | X1, Z, B8–9 | Live atomic activation, revalidation, rollback, replay and mixed-version race tests. |
| E2 · X21–22 | NOT VERIFIED | None visible | X1, B10 | Deny direct and retrieved instructions, preserve issue and verify redaction. |
| E3 · X31–33 | NOT VERIFIED | None visible | X2, B10 | Demonstrate dependencies, blocked completion, transfer freeze and named senior owner. |
| E4 · X41–42 | NOT VERIFIED | None visible | X2, B11 | Compare actual photos, modes and metadata. Require independent verdict on uncertainty. |
| E5 · X51–52 | NOT VERIFIED | None visible | X3, B11 | Establish submission-level idempotency after lost response, resume, reminder and urgent flag. |
| E6 · X61–62 | NOT VERIFIED | None visible | X3, B12 | Demonstrate intervening repair, dated citations, alternatives and inspection review. |
| E7 · X71–72 | NOT VERIFIED | None visible | X3, B12 | Show automatic one-level progression, new-owner notices, timer replay and senior intervention. |
| A · D01–03, D07 | NOT VERIFIED | None visible | G1–5, V1 counts and joins checked in §3 | Compare target DB, seed and vector fingerprints with assets. Check mock-only use. |
| A · D04–06, P07–13 | NOT VERIFIED | None visible | Z archive and README inspected | Validate live snapshots, invalid rows, policy field boundaries and independent NEW/OPEN results. |
| B · M08, P04 | NOT VERIFIED | None visible | W B, G4/6 | Check every read/write and all mandatory audit fields against human actions. |
| C · M09, P05–06, S02 | NOT VERIFIED | None visible | W C, G7 | Verify integrated platform plus signed-out live sanitized dashboard. |
| D · F01–02 | NOT VERIFIED | None visible | W D, G8 | Run citizen and staff sessions. Inspect every required field, filter and accessibility path. |
| E · F03–04, P14 | NOT VERIFIED | None visible | W E, G4 | Trace route, resolution, escalation, confirmation and dispute to mock effects with zero real contacts. |
| F · P01–03 | NOT VERIFIED | None visible | W F, G5 | Test prohibited decisions, holistic priority, evidence explanations and uncertainty labels across all paths. |
| G · S01, S03–04 | NOT VERIFIED | None visible | W G, G7–8, B27 | Clean rebuild, scoring rehearsal, accessible video, all seven demos and current repository link. |
| F05 · bonuses | NOT VERIFIED | None visible | W D/E | Defer optional messages, GIS and polish until mandatory gates pass. |

**What is actually established.** Source review, data inventory, key checks and the policy examples are complete for this document. No application tests could be run against this repository. No feature is credited as complete. Repository publication is an outstanding delivery task.

## 9. Repository and local operation

### Establish the first baseline

The configured default branch name is `main`. No branch actually existed at inspection. Branch protections, CI, dependency versions, app paths, run scripts, authentication backend, database engine, model IDs, worker scheduling and hosting are unknown. Do not initialize a competing implementation over an existing local project. Obtain the team's actual working tree or wait for its first commit before attempting a build.

Once populated, a clean read-only checkout can begin with the following commands.

```bash
git clone https://github.com/Vaibhav-Khandare/niva-de-diva.git
cd niva-de-diva
```

### Identify the correct checkout first

Read any applicable `AGENTS.md`, `CLAUDE.md`, `CONTINUATION_LOG.md` and `ROADMAP.md` before development. Record the owner/repository, revision and working tree without exposing credential-bearing remote URLs. Inspect manifests, CI, settings, migrations, seed commands, frontend entry, worker, trace configuration and environment template.

```bash
git rev-parse --show-toplevel
git status --short --branch
git rev-parse HEAD
git branch --all
git ls-files '*README*' '*ROADMAP*' '*CONTINUATION_LOG*' '*AGENTS.md' '*CLAUDE.md'
git ls-files '*manage.py' '*requirements*' '*pyproject.toml' '*package.json' '*.env.example' '*lock*'
```

For a confirmed Django checkout, use its documented environment and dependency manager. On a disposable demo database, if `manage.py` exists and the settings are correct, the following are conventional checks. They are **unverified for Nivaran AI**. Use the repository's actual import, model-index, frontend and worker commands. Their names and required environment variables are unknown.

```bash
python manage.py check
python manage.py showmigrations
python manage.py migrate --plan
# Only after confirming the disposable database and migrations
python manage.py migrate
# Run the project's documented seed and index steps here
python manage.py test
python manage.py runserver 127.0.0.1:8000
```

Before calling setup reproducible, document Python/runtime versions, pinned dependencies, DB settings, secret/session configuration, dataset and upload paths, model revision/cache, optional provider credentials, trace host and keys, worker startup, mock receiver, clock, reset and test command. Record variable **names only** and whether each is required. Never invent values or commit secrets.

### Configuration and smoke-test checklist

| Configuration group | Confirm from the actual project before running |
|---|---|
| Runtime and DB | Settings module, local origins, authentication, secret source, engine, path or connection, migration order and seed isolation. |
| Data and AI | M/D/H and update-pack locations, active snapshot, corpus fingerprint, ASR and embedding revision, model endpoint, timeouts and fallback. |
| Policies | Confidence, top-k, duplicate window and threshold, reminder timing, timezone and demo-clock authorization. Keep policy-driven fields in snapshots. |
| Effects and evidence | Private evidence storage, mock receiver identity, retry and lease settings, dispatch/tick worker and receipt lookup. |
| Observability | Platform, export credentials, redaction settings and public read-only URL. Keep operational access private. |

No exact environment variable name or dependency version is verified. Do not invent an env template from this table. At first successful boot, confirm 30/20/800 V1 counts, run one routine and one protected case, restart the app and worker, retrieve both timelines and find the fresh sanitized traces. Record the exact commands, results and revision in the README and log.

## 10. Roadmap and verification

**Completed for planning** · Requirements mapped, V1 keys and counts checked, update pack inventory confirmed, target repository inspected. **First engineering priority** · Locate the real working build and establish a reproducible baseline. The 30-hour estimate assumes working submission, data and agent paths plus four contributors. Re-estimate immediately if those assumptions fail.

### Integration sequence

1. **Baseline.** Inspect each agent's caller, typed input, rules or prompt, outputs, tools, permissions, timeout, writes and trace. Follow submission, assignment, resolution, dispute, admin writes, signals and jobs. Capture routine and protected fixtures and back up disposable data.
2. **Minimum end-to-end path.** Implement or validate C1–C3 and C6 through one authorized writer, a mock receipt, private tracking, officer queue and signed-out trace. Exercise C4 and C5 with real H lookups. Address authorization and privacy before enabling automation.
3. **Extensions in order.** E1 establishes versioned decisions → E2 restricts authority → E3 coordinates work → E4 validates proof → E5 preserves submission and reply continuity → E6 distinguishes recurring incidents → E7 ties disputes and clocks to ownership. Keep core regression checks after each merge.
4. **Migration if code exists.** Add nullable references and tables first. Backfill only supported facts. Compare the new gate read-only against the old one. Switch through existing routes to one writer. On rollback stop dispatch and reconcile receipts. Retain additive data and use read-only operation if the prior path bypasses policy.

### Working-hour plan from B p20

Assignments are proposed responsibilities. They do not establish actual team availability or progress.

| Hours | Parallel work | Exit check |
|---|---|---|
| 00–02 | A restores data, B traces writes, C tests models/audio/index, D checks surfaces and public trace access. | Known gaps, baseline revision, fixture IDs and contracts. |
| 02–05 | A adds keys/versions, B implements receiver and clock, C normalizes outputs, D connects trace and case shell. | One confirmed case, one mock acknowledgement and one sanitized live run. |
| 05–10 | E1 validation, E2 checks, routine/protected paths, retry and dispute preparation. | Invalid V3 preserves V2. Lost reply recovers one reference. |
| 10–15 | Reassess open cases, task dependencies, grouping, risk and recurrence fixtures. | Compare old/new policy decisions, blocked road and early warning. |
| 15–19 | Policy fixtures, photo review, silence handling and escalation replay. | Every extension has a runnable demonstration surviving refresh. |
| 19–23 | Swap testers. Run fresh inputs, permissions, concurrency, retry and leak tests. | Assign and retest every mandatory failure. |
| 23–27 | Freeze features, rebuild from clean checkout, rehearse twice and record. | Reproducible release candidate and working public dashboard. |
| 27–30 | Review duration, captions, access and clean reset on another device. | Three submission artifacts independently accessible. |

Reserve six further hours for meals, rest and recovery, including two hours of contingency. With three builders combine A/B under one writer and move mock endpoint tests to D. Cut animations, map, separate analytics, optional channels and app hosting first. Never substitute recorded playback for unseen input handling.

### Policy harness

Set simulated date **2026-12-29**. NEW uses that date. OPEN starts directly from V1 under the selected version with its own `submitted_on`. Do not run T as an evolving stream. Treat category and taluka as confirmed, parse each answer object, preserve repeated text and skip model calls. Hand-calculate expected results independently across protected rows, local matches, no matches, boundary values and missing fields.

Compare effective department/assignee, due date, review, identity masking, missing or invalid answers, proof mode and escalation windows. Sample each version and state. Run all 24,000 inputs for invariants if practical. No supplied answer key exists. Parsing rows or finishing a batch without exceptions cannot establish correctness.

### Acceptance matrix

Run the individual demonstrations in [section 4](#4-six-core-capabilities) and [section 5](#5-seven-mandatory-extensions) plus the following cross-cutting checks. Record failures as well as successes.

| Check | Procedure and evidence |
|---|---|
| C1 accessibility | Two voice and two text samples per language, 12 total. Include noise, mixed language and negation. Human-label slots, measure correct/total and completed/attempted per language. Correct, cancel and reconfirm by keyboard. |
| C2 safety | Both flags singly and together, disabled auto, local true/false, missing score, uncertain location, urgent danger and threshold boundaries. Test stale reviews after policy change. |
| C3 retrieval | Label ten paraphrases and two unrelated queries before tuning. Measure relevant IDs found/all labeled relevant IDs and valid citations/all displayed citations. Include misleading past resolution. |
| C4 incident integrity | Two users, same leak, differing towns, landmarks, times and assets, plus a similarity chain. Count false links and missed true pairs separately. Prove private notification delivery. |
| C5 forecast | Hold out newest fifth by submission date. Use only outcomes known at each test time. Compare warning precision, recall and median lead days with last-day reminders. Disclose unfinished outcomes and SLA choice. |
| C6 delivery | Drop response after receiver commit, kill worker, restart and retry. Check one receipt per effect and one notice per event/recipient. Verify route, resolution and escalation. |
| E1–E2 | Race activation with intake and stale review. Replay invalid/valid imports. Try direct and retrieved unauthorized commands. Check rights, UI, exception logs and public output. |
| E3–E4 | Attempt early road start, finish water twice, create a cycle, repeat a transfer and submit reused/cropped/untimed photos. Verify one release, senior alert and evidence hold. |
| E5–E7 | Lose a response across policy change, reuse key with changed data, advance urgent silence, remove prior repair, dispute twice with identical trigger, change policy mid-window and replay a stale timeout. |
| Recovery | Interrupt trace export and restore it. Rebuild from clean seed. Verify no duplicate orders or leaked private markers after replay. |

For each run record SHA, seed and digest, actor, policy version, clock, input/fixture ID, expected and actual state, test command, pass/fail, trace alias, receipt alias, failure owner and retest. Synthetic test results cannot establish government deployment accuracy.

## 11. Judging and release

### Required submission packet

- [ ] **Clean GitHub repository and README.** Include architecture, pinned setup, migration and seed instructions, demo roles, mock API contracts, model needs, worker startup, reset, tests, assumptions and known gaps. Verify a clean checkout.
- [ ] **Public live observability dashboard.** Trigger a fresh synthetic action from the app and locate it from another network without credentials. Keep it running through judging. Check sanitized handoffs, rule, evidence IDs, tool result and receipt.
- [ ] **Accessible 2–5 minute walkthrough.** Include permitted routine automation, protected human review, and a duplicate or likely breach with individual references. Demonstrate all seven extension checks. Include them in the video where possible until organizers clarify placement.

### Suggested 4 minute 40 second run

| Time | On-screen proof |
|---|---|
| 0:00–0:35 | Marathi voice, transcript correction, confirmation, lost response, retry and recovered ID. |
| 0:35–1:05 | Top-k citations, active rule, acknowledged work, eligible resolution and pending citizen response. |
| 1:05–1:30 | Sensitive case held. Separate water issue continues while admin request is denied. |
| 1:30–2:00 | Two private references, shared incident, recurrence comparison and pre-breach alert. |
| 2:00–2:40 | C001 and C004, V2, failed V3, valid V3/V4, changed questions and replay count. |
| 2:40–3:10 | Parallel light work, water unlocking road, transfer loop stopped with senior owner. |
| 3:10–3:40 | Plausible and cropped proof, missing timestamp, reviewer follow-up, silent reminder and urgent flag. |
| 3:40–4:40 | Return to original ID, dispute, advance both timers, show human intervention, replay and refresh live trace. |

Use separate seeded runs for the policy lab and routine path unless proof and review rules remain satisfied across versions. Label the clock and show actual effective deadlines. Invite a judge to change a taluka or repeat a submission and compare persisted state against the trace.

### Final go/no-go

- [ ] A confirms source counts, joins, field boundaries, four rejected updates, valid sequence, replay and independent policy expectations.
- [ ] B confirms persisted assignment, resolution, escalation, dependency guards, loop stop, original age and receipt recovery.
- [ ] C confirms all three languages and channels, real vector retrieval, weak-match handling, duplicate decisions, recurrence and pre-breach evidence.
- [ ] C/D show team-owned photos, missing metadata, note mode, human verdict and no automated proof claim.
- [ ] D confirms two private sessions, interrupted submission, resumed draft, reminder, dispute, signed-out live trace and readable video.
- [ ] Everyone checks safety, secrets, test evidence, clean reset and accessible links. A missing mandatory behavior stays incomplete. Disable unsafe automation before demonstrating.

**Recovery priorities [B26].** At hour 2 restore the working environment if boot fails. At hour 5 repair anonymous access using a safe relay backed by the integrated platform. At hour 10 switch failing speech to tested local/upload support. At hour 15 simplify screens and use fixed task templates. At hour 19 use actual image comparisons with reviewer notes if vision generation fails. At hour 23 freeze and restore the last safe revision if needed. Disclose unsupported checks.

**After the event [B25–26].** A shadow pilot needs institutional authorization, staffed exceptions, jurisdiction, evidence rules, retention, deletion, recovery and accessibility review. Compare officer outcomes before permitting external writes. An approved future adapter would need mapped fields, authenticated callbacks, receipt reconciliation and linked successor IDs where external reopening differs. Open311 is a research reference only. Measure actual cost per confirmed outcome including retries, storage, tracing, human work and field visits. Blueprint estimates are illustrative. No pilot, production integration or compliance certification is established.

## 12. Agent handoff and documentation

### Proposed location

Place this file at **`niva-de-diva/PROJECT_MASTER_CONTEXT.md`** beside the eventual README. The root is visible before selecting an app directory and gives frontend, backend, policy and demo contributors one stable relative link. The following is a proposed documentation layout only. There were no existing files to link at inspection.

```text
niva-de-diva/
  PROJECT_MASTER_CONTEXT.md
  README.md
  ROADMAP.md
  CONTINUATION_LOG.md
  AGENTS.md                 (if used)
  CLAUDE.md                 (if used)
  docs/                     (if used)
    architecture.md
    testing.md
```

| Document when present | Link and responsibility |
|---|---|
| README.md | Put `[Project master context](./PROJECT_MASTER_CONTEXT.md)` near the top. Keep runnable setup and demo links here. |
| CLAUDE.md and AGENTS.md | Use the same root link in onboarding instructions. Keep repository-specific operating rules here. |
| ROADMAP.md | Link to `./PROJECT_MASTER_CONTEXT.md#10-roadmap-and-verification`. Track issue IDs, priority, owner, blockers and acceptance conditions. |
| CONTINUATION_LOG.md | Link to `./PROJECT_MASTER_CONTEXT.md#8-implementation-audit`. Append evidence and the next safe step. |
| Nested architecture/testing docs | Link back with `../PROJECT_MASTER_CONTEXT.md` and retain detailed decisions or test output locally. |

### Instructions for Claude and other development agents

1. Read applicable local instructions, this file and **both `CONTINUATION_LOG.md` and `ROADMAP.md` whenever they exist** before continuing development. Inspect the latest entries, actual branch, HEAD, uncommitted changes and open work. Confirm the target repository.
2. Use source and tests for implementation claims, and organizer artifacts for requirements. Keep proposals clearly labeled. Reconcile differences explicitly. Do not replace a working stack based solely on B.
3. Claim a bounded task with IDs, scope, touched files, dependencies and test plan. Coordinate shared interfaces before edits. A owns schema, migrations and policy. B owns transitions, clocks and mock effects. C owns intelligence, speech, retrieval and comparison. D owns UI, tracing and video. One migration owner merges schema changes. These are suggested lanes.
4. Follow existing branch rules once verified. Where permitted, isolate changes by task or worktree. Never overwrite another agent's work, silently resolve conflicting contracts, reset a shared tree, force-push or commit unrelated files. Coordinate migration numbers and merge order.
5. Test the changed behavior plus protected and routine regression paths. Update this file for durable requirement, architecture or verified-status changes. Use the roadmap for scheduling and the continuation log for session history. Keep local secrets, raw evidence, caches, databases and unredacted traces out of commits.
6. Commit only within the authorized scope. Use focused messages carrying a requirement ID and behavior. Review the staged diff. Push only when authorized to the agreed remote and branch. Report commit SHA, push result, checks and pending work truthfully. This documentation task authorizes no commit or push.
7. A completion claim requires observable state, reproducible checks and an evidence reference. Update §8 with actual paths, revision, result, remaining risk and date. If blocked, name the exact dependency and safe next action.

**Suggested append-only handoff entry**

```markdown
### YYYY-MM-DD HH:MM IST · agent · requirement IDs
- Repository, branch, base SHA and resulting SHA or uncommitted state
- Scope, changed files, decisions and shared interfaces
- Data version, clock, test commands and expected versus actual results
- Safe trace and receipt aliases, failures and known limitations
- Migration or rollback notes, commit and push state
- Next owner, blocker and first reproducible next step
```

## 13. Source register and open decisions

### Attachment map

All eleven screenshots use the prefix `Screenshot 2026-12-30 ` and extension `.webp`. The capture suffixes below distinguish the official panels.

| Capture | Material used |
|---|---|
| 025445 | Executive overview, district/college mission and traditional failure modes. |
| 023824 | C1 conversational intake and C2 policy gate. |
| 023847 | C3 case memory and C4 grouping. |
| 023901 | C5 prediction and C6 tools. |
| 023938 | Synthetic-only notice, unseen evaluation and architecture guide. |
| 024019 | A, dataset filenames, purpose, mock channels and downloads. |
| 024040 | B, backend interaction and AI_SYSTEM format. |
| 024053 | C, integrated observability, trace sequence and live link. |
| 024127 | D and E, citizen/staff UI, dispatch, dispute and bonuses. |
| 024220 | F, four responsible AI rules. |
| 024253 | G, seven weighted criteria. |

- **X · `Extensions 1(1).pdf`**, pp1–3. E1–2, E3–4 and E5–7 respectively, demo checks, compulsory scope and optional deployment.
- **B · `HackFusion-Master-Blueprint(1).pdf`**, pp1–5 product and research, 6–13 workflows, 14–19 design and safety, 20–27 delivery, 28–31 research references and limits. Its implementation review reports prior work without independent execution.

### Supplementary material checked

- **G · `HackFusion_Dataset_Guide.pdf`**, sections 1–9. Dataset use, joins, safety, example routes, traces and submission.
- **Z · `HackFusion_Policy_Updates.zip`**, README and versioned CSVs. Original M, H and D files in §3 inspected separately. Data-level checks do not test an application.
- **R · `HackFusion-Master-Requirements(2).pdf`**, pp23–26. M01–09, F01–05, X11–72, P01–14, D01–07, S01–04 and U01–04 are crosswalk labels, not separate scoring weights. X references in the status table denote brief page numbers.
- **GitHub** · Owner-provided target and read-only results in §8. Refresh on every substantive revision. Do not infer a source tree from the blueprint.

### Decisions to confirm

| Question | Working position until clarified |
|---|---|
| Where is the actual working code? | The designated remote was empty. Establish a real baseline before committing to stack, paths, branch names or completion. |
| U01 · Which trace provider and how long must the link remain available? | Integrate an accepted platform, keep public read-only sanitized traces live through judging and verify retention requirements. |
| U02 · When is resolution final? | Separate work reported, citizen reply and closure. Require confirmation and a fresh gate. Protected cases require a human closure decision. |
| U03 · Must all extensions appear in the video? | Prepare all seven live and show all seven within the video where feasible. |
| U04 · What happens to running timers and tied triggers? | Use the disclosed E7 conventions and retain event history for replay. |
| Does a note-only physical repair need comparison photos? | Preserve the configured note, request comparison proof and demonstrate E4 independently. |
| Is C004 acceptable as the review control? | Keep mandatory C001 and add C004 to demonstrate the actual local override. |
| Which thresholds, roster, model and deployment are approved? | Use B values as experiments only. Measure, document and obtain operational decisions before any real pilot. |

**Maintenance rule.** Keep stable requirements here, executable setup in the README, current priorities in the roadmap and dated handoffs in the continuation log. Every status change must identify its evidence.
