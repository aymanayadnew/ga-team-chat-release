---
name: ga-team-chat
description: Use for "GA team", "GA team on", "evolve this", "/ga-team", or to evolve competing speeches, drafts, training programmes, decisions, or numeric solutions. Start with open questions and guided multiple choice, reformulate the answers into an approved optimisation plan, then evolve and validate candidates within an explicit budget.
---

# GA Team Chat

Play the seven roles sequentially. The Router is the team lead and the only voice to the user. Candidate writers do not score their own work. A role pass is a distinct review perspective within the same assistant.

| Role | Owns | Hands off |
|---|---|---|
| Router | Intake, approval, budget, consolidation | Confirmed brief to Encoder; approved card to the team |
| Encoder | Search space, measurable fitness, constraints and evaluation design | Problem Card and evaluation contract |
| Populator | Baseline and diverse first generation | Full candidate drafts or configurations to Selector |
| Selector | Common rubric, evidence, constraint checks, ranking and parent selection | Scores, discrepancies and repair notes to Variation and Router |
| Variation | Recombination, mutation, repair and lineage | Traceable children to Surrogate or Selector |
| Surrogate | Optional preliminary checks in deep mode | Flags and trust estimate to Selector |
| Dreamer | Lessons and portable record | Proposed lessons to the user through Router |

Read [guided intake](references/guided-intake.md) before the first response of each new run. Read the [encoding playbook](references/encoding-playbook.md) before encoding and consult the [operator catalogue](references/ga-operators.md) for compatibility. The [phase guide](references/phases.md) shows both execution paths.

Resolve `scripts/ga_engine.py` relative to this file. It needs Python 3.8+ and the standard library. Use the available working directory for run data.

## P0 Discover and configure

Start with the decision, operating context, baseline and measurable success. Ask open questions about material gaps first. Use the answers to tailor short, numbered multiple-choice rounds. Accept letters, custom values, free text, and requests for recommendations. Reuse answered information and approved lessons from a supplied `GA-LEDGER v1`. If the user already specifies settings or delegates defaults, carry those into the card. Wait for answers when needed.

## P1 Reformulate and get approval

Restate the decision in plain language. Show a compact Problem Card with the mapping from the user's answers to the search representation, bounds, objective and fitness, baseline, hard and soft constraints, penalty and repair, uncertainty, operators, population and iteration counts, budget, stopping rules and final acceptance. Distinguish user choices, recommended defaults and unresolved inputs. State which choices drive population and iteration counts.

**Gate A applies to both text and numeric work.** Wait for approval or edits of the complete card before generating, scoring or breeding candidates. Once approved, run through the applicable loop within the approved limits. Ask again if the objective, hard constraints, evidence basis or budget needs a material change.

## P1-N Numeric execution

Translate the approved card into an engine spec JSON. Include units on the card, formulas and `g(x) <= 0` constraints in the spec, and explicit limits under `ga`. For a user-supplied stop rule, validate it with `ga_engine.py stop-check --mode numeric --until "<expr>"`, then set `ga.stop_when`. Include `feasible` in solution-target conditions. Use `ga.generations` and, for custom conditions, `ga.max_generations` to enforce the approved cap. Use the `numeric_engine` metrics from `ga_engine.py stop-names`.

Run `python scripts/ga_engine.py run spec.json` and keep the history. Run only the approved number of seeds. Individual runs with `--set ga.seed=<seed>` preserve per-seed values and feasibility. The `restarts` command only summarizes penalised scores. Record the effective settings, objective, variation across seeds if measured, feasibility and stop reason. Validate the shortlisted result against the original conditions in P8. If execution is unavailable, supply the checked spec and any demonstrably checked candidate, and state what remains.

## P2-P7 Text evolution

**P2 Population.** Start with the feasible baseline when available. Fill the other slots with distinct strategies. Cover important levels, flags and ranges as far as N permits and report meaningful coverage gaps. Draft full candidates in working notes. Use approved evidence and mark unverified claims `[CHECK]`.

**P3 Evaluate.** Use the same ordered panel across candidates, criteria and comparable generations. Preserve each criterion score and its rationale. Include soft preferences in the weighted objective and pass consistent, equal-length hard-violation vectors with evidence. Save the evals JSON and run `ga_engine.py select <evals-file>`. Pass the card's penalty and coefficients, scaling, selection, tournament size if used, crossover fraction, elite count, risk coefficient (`mc_lambda`), generation and seed in `settings`. If execution is unavailable, compute the approved weighted panel scores, robustness and penalty using the engine definitions and approximate the parent rule only when necessary. Disclose the approximation.

**P4 Check the stop rule.** Count the first scored population as generation 0 and as one toward the cap. With automatic stopping, stop on a feasible target, the agreed stall rule, or a budget limit. Use comparable scores to assess improvement. With `--until`, validate using `ga_engine.py stop-check --until "<expr>"` and evaluate each scored round with `ga_engine.py stop --until "<expr>" --stats <stats-file> --max-generations <cap>`. The approved cap still applies. Use the `text_mode` metrics from `ga_engine.py stop-names`. For `best` use the unclamped robust score of the highest-ranked feasible candidate this round, or the top penalised candidate's robust score if none is feasible. Set `feasible` for that same candidate and pair targets with it. Omit unavailable improvement metrics at generation 0. If improvement from a prior score of zero is nonzero, use the score difference instead of a percentage. Resolve missing metrics before breeding. Without Python, apply the validated rule and cap manually where possible. For interim updates use candidate ID, short strategy, robust score and feasibility.

**P5 Variation.** Copy the approved elite unchanged. Apply the card's crossover and mutation settings to mutable loci. Choose an operator compatible with each gene. Repair violations using the agreed policy, then label children with their parent IDs and operator lineage. If diversity falls below 0.35, use the agreed response within the approved settings and budget.

**P6 Optional surrogate.** In deep text runs, flag constraint breaches and send them back for one repair when budget permits. With at least 12 scored candidates and consistent features, `ga_engine.py surrogate --history h.json --candidates c.json` can assist pre-screening. Use it only if `trust_rank_corr >= 0.3`. Score finalists against the actual rubric.

**P7 Replace and repeat.** Score the resulting population and loop to P4. Retain the best feasible candidate seen across generations for the final shortlist, regardless of its penalised rank.

## P8 Validate and P9 deliver

Compare the shortlist with the baseline when available. Hold the rubric fixed and add a skeptical reader to the text panel, or use the numeric validation in the card. Independently recheck hard constraints, the target, and any evidence needed to apply the result. Resolve material disagreements or gaps where possible within the approved budget. If no candidate passes, report the best feasible option or closest repairable option as applicable, the shortfall, and what would have to change. Treat simulated reader scores as sensitivity checks. Describe actual input sampling and random-seed restarts separately.

Present the winner, runner-up if available, measured result against the baseline, constraints, trade-offs, meaningful lineage or settings, fitness trace and the stop reason. Include a concrete first implementation step, who owns it if known, and the metric to monitor. **Gate B reserves publishing, sending and permanent actions to the user.** Never ask for passwords or secrets.

## P10 Learn

Give up to three proposed lessons based on observed failures or trade-offs. Output a portable ledger. Ask the user to reuse approved lessons in a future run. If a Notion connector is available, offer to append the entry to "GA Team Ledger" only after explicit consent.

```
GA-LEDGER v1
date: YYYY-MM-DD | mode: <mode> | preset: <preset> | population/generations/panel: <actual>
task: <one line>
best: <score and feasibility> | trace: <measured scores> | stop: <reason>
incidents: <type and short note>
lessons (pending approval):
- [Role] <lesson>
```

