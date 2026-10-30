# Jury Questions and Answers

## The idea

**Why not just use RAG or ChatGPT with search?**
Standard retrieval searches everything and trusts everything it finds. We decide where to look before searching and judge what we found afterwards. Against a baseline that differs only in source ranking, on the same budget, we score 0.95 against 0.90 with fewer retrievals.

**Who would use this?**
Teams building agents over internal knowledge: support bots, internal help desks, engineering copilots. Anyone whose agent reads several sources that can disagree.

**What is actually new?**
Calibrated decisions at every step, measured rather than assumed; a baseline ladder that isolates what each part adds; and delivery as an MCP server so any agent can use it.

## The technology

**What is Jev and why use it?**
A decision model from TypeSafe that returns typed answers with probabilities, not free text. Each decision costs about $0.00001 and takes about half a second. We justified it with data: a rule-based version of the same engine scored 0.35 against Jev's 0.95.

**Where is the LLM used?**
Only to write the final sentence from evidence we already accepted. It never decides anything. If it cites a record it was not given, that citation is dropped; if it cites nothing valid, we withhold.

**How do you rank sources?**
One Jev call reads the question plus every source's description and returns how likely each source is to help. Sources below 0.15 are skipped.

**How do you score evidence?**
Four factors. Relevance and directness come from Jev. Authority comes from the source and the author's role. Freshness decays with age, and a record replaced by a newer one on the same topic is penalised. A logistic model fitted on practice questions combines them into one probability.

**How do you handle contradictions?**
Jev checks the top records in pairs. When two contradict, the one with higher credibility (authority × freshness) wins if the gap is clear; otherwise we search further or present both sides.

**When does it refuse?**
It asks for clarification when the question is too vague or the evidence shows two meanings, and withholds when the budget runs out without enough evidence.

**How does the budget work?**
Every search call goes through a counter that stops hard at the limit. The unit (calls, tokens, or both) is a setting because the organizers define it. Discovering sources is free.

## Evidence and evaluation

**How do you know it works?**
20 practice questions with gold answers and gold evidence, run through four systems on the same budget. We report accuracy, evidence precision and recall, correct refusals, calls, cost, latency, and calibration.

**Isn't your test data biased? You wrote it.**
Yes, and we say so. It is small and ours. It includes the cases the brief describes (outdated, conflicting, irrelevant, ambiguous), and the organizers' practice set is the real test. Plugging it in is one adapter file.

**What is calibration and how good is yours?**
If the engine says 80%, it should be right about 80% of the time. We measure it for every probability we report. Evidence support is reasonably calibrated (cross-validated ECE ≈ 0.11). The ambiguity probability is not (ECE ≈ 0.56), which is why we only clarify before searching at 0.9 or above.

**What doesn't work yet?**
"What is the status of Atlas?" should get a clarifying question because there are two Atlases; the score sits near the threshold, so it sometimes withholds instead. The adaptive source priors did not help on our evenly spread test set, so they are off by default.

## Reliability and scale

**What if the AI service goes down?**
Jev failures switch automatically to a rule-based decider, and the switch is logged and counted in the results. Answer-model failures are reported honestly with the evidence found.

**How fast is it?**
Typical answers take 3–5 seconds: about half a second per decision and a few seconds for the answer model. Vague questions return in under a second.

**Does it scale?**
Each source plugs in through one interface, so adding one needs no engine changes. Decisions are batched, one model call per stage, so cost grows slowly with the number of sources.

**How would a company deploy it?**
Run it as an MCP server next to their agent and register their sources as MCP servers. Their agent then asks the engine instead of searching everything itself.
