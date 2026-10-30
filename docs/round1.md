# Context Selection Engine: Problem and Proposed Solution

Challenge 1: An Intelligent Context Selection Engine

## The problem

AI agents now reach company knowledge through many connected sources: documentation, team chat, issue trackers, repositories. These are usually connected through MCP or similar integrations. The common approach is to search everything and hand the results to a language model. That causes three failures:

1. **Cost.** Every source searched costs time and money, and most searches return nothing useful.
2. **Noise.** Irrelevant results crowd out the record that actually answers the question.
3. **Conflicting answers.** Real knowledge goes stale. A policy doc says one thing, a newer ticket says another, and someone guessed a third in chat. The agent often picks the wrong one, and states it with confidence.

The agent needs to decide three things: **where to look**, **what to trust**, and **when it does not know enough**.

## Why it matters

- Support bots that quote an outdated policy create refunds, escalations, and lost trust.
- Internal assistants that mix a stale doc with a newer decision send engineers in the wrong direction.
- Coding agents that read old tickets fix problems that were already fixed.

In each case the failure is not missing information. It is choosing the wrong information and not saying so.

## Who it is for

Teams building AI agents and assistants over internal knowledge: support automation, internal help desks, engineering copilots, and any agent connected to several MCP sources. They need answers that are correct, cheap, explainable, and willing to say "I don't know".

## Proposed solution

A decision layer between the agent and its sources:

1. **Check the question.** If it is too vague ("Is it fixed?"), ask what is meant before searching.
2. **Rank the sources.** Use the question and each source's description to estimate how likely each source is to help, and skip the unlikely ones.
3. **Retrieve within a fixed budget**, best source first, and confirm with a second source before stopping.
4. **Score every result** on relevance, directness, authority, and freshness. Mark records that a newer one on the same topic has replaced.
5. **Settle contradictions** by credibility (authority × freshness), so a recent lead-engineer ticket beats an old doc and a guess in chat.
6. **Decide:** answer with citations, answer with both sides of an unresolved conflict, ask for clarification, or withhold.
7. **Log every decision** so anyone can see why a source was chosen and an answer trusted.

Workflow diagram: [`workflow.svg`](workflow.svg)

## What is new

- **Calibrated decisions.** Every decision uses TypeSafe Jev, a model built to return typed, calibrated probabilities instead of free text. We measure that calibration ourselves (Brier score, ECE) instead of trusting the vendor.
- **Proof that isolates each part.** We run a ladder of systems on the same budget. The required baseline is our engine with only source ranking removed, so the comparison shows exactly what query-aware source selection adds. A rule-based version shows what the model adds.
- **Built for agents.** The engine runs as an MCP server, so any MCP agent can hand it "where to look and what to trust".
- **Never invents a citation.** The answer writer only sees accepted evidence, and any citation it makes up is dropped.

## Expected outcomes

| Outcome | Measure |
|---|---|
| Better answers than the baseline | Accuracy against the practice answers |
| Better evidence | Precision and recall of cited evidence against the gold evidence |
| Honest refusals | Correct clarify and withhold decisions |
| Less retrieval | Calls and cost per question under the same budget |
| Trustworthy confidence | Calibration of every reported probability |
| Inspectable decisions | A full trace per question |

## Results so far (20 mock practice questions, real Jev, budget 6)

| System | Accuracy | Evidence precision / recall | Avg retrieval calls |
|---|---|---|---|
| B0: search everything | 0.75 | 0.79 / 0.96 | 6.0 |
| B1: required baseline, no source ranking | 0.90 | 0.86 / 0.93 | 3.0 |
| Engine | **0.95** | **0.93 / 1.00** | **2.4** |

The mock set is small and written by us; the organizers' practice set is the real test.
