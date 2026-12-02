# Encoding playbook: turning any topic into an objective function

The GA needs four things: **what is a solution** (chromosome), **what is better** (objective function),
**what is allowed** (boundary conditions and constraints) and **what it costs to break a rule** (penalty).

## Universal recipe
1. **Decision variables  genes.** List the 4 to 9 decisions that most change the outcome.
2. **Objective  weighted criteria** (0 to 10 rubrics with anchors at 3, 6 and 9, weights summing to 1).
3. **Hard constraints  penalty.** Each gets a violation measure in [0, 1].
4. **Boundary conditions  the search space.** Sources, tone range, format, audience, what must never be invented.
5. **Personas  Monte Carlo panel.** 3 or 4 real readers or stakeholders, one of them a sceptic. Robust fitness = mean - ?�std.

## Gene kinds and the operators that suit them
| Gene kind | Example | Crossover | Mutation |
|---|---|---|---|
| text (symbolic) | hook, key message, story, case, closing line | block (single/two point, scattered), blend (arithmetic, intermediate), heuristic (amplify the winner) | bitwise reset (new strategy), gaussian (light reword) |
| real [0, 1] | emotion  evidence balance, density, risk appetite | arithmetic, intermediate, heuristic | gaussian, creep |
| gray (ordinal 1..L) | formality 1-5, length band, technical depth, interactivity level | scattered, two point | **creep** (�1 level) |
| binary (flag) | include a statistic? include a Q&A? include an icebreaker? | scattered | bitwise flip |
| order (sequence of sections or modules) | storydataask vs datastoryask | two point on the order | swap, invert, scramble |

## Mode templates

### Speech / talking points / remarks
- Genes: G1 hook (text) � G2 core message (text) � G3 proof type (gray: anecdote  statistic  case  expert) � G4 story (text) �
  G5 emotionevidence (real) � G6 formality (gray 1-5) � G7 call to action (text) � G8 section order (order)
- Criteria: resonance with the audience 0.30 � clarity and memorability 0.25 � credibility and evidence 0.20 � fit with the stated brief 0.15 � delivery (spoken rhythm) 0.10
- Hard constraints: length or time band � mandatory messages � no unapproved commitments or figures � protocol and red lines
- Personas: decision-maker (sceptic) � technical expert � general audience or media

### Draft (brief, note, article, email, post)
- Genes: G1 opening/BLUF (text) � G2 structure (order) � G3 depth (gray) � G4 evidence density (real) � G5 tone (gray) � G6 ask/next step (text)
- Criteria: purpose achieved 0.35 � accuracy 0.25 � concision 0.20 � tone fit 0.20
- Hard constraints: word limit � required sections � factual sourcing � confidentiality

### Training (programme, session, curriculum)
- Genes: G1 learning objectives (text) � G2 module sequence (order) � G3 activity mix lecturepractice (real) � G4 interactivity (gray) �
  G5 assessment type (gray) � G6 case studies (text) � G7 pre-work (binary) � G8 duration split (real)
- Criteria: objective alignment 0.30 � learner engagement 0.25 � transfer to the job 0.25 � feasibility (time, trainers, venue) 0.20
- Hard constraints: total hours � audience prerequisites � budget � accessibility
- Personas: novice participant � experienced participant (sceptic) � sponsor or manager

### Real-time problem / decision
- Genes: the decision levers (what to do, how much, when, who, in what order), each coded to fit: amounts are real, options are binary, priority levels are gray, sequencing is order
- Objective: expected value of the outcome (benefit - cost - risk). Ask for the time horizon.
- Hard constraints: budget, legal or procedural rules, deadlines, capacity. Soft: reputational and stakeholder acceptance.
- Monte Carlo: personas become **scenarios** (optimistic, base, pessimistic, plus one shock); robust fitness = mean - ?�std
  across the scenarios, so options that only work in the good case lose.
- If the levers and outcome can be written as formulas, switch to **numeric mode** and use the engine.

### Numeric (engineering or quantitative)
Write an engine spec (see the `ga_engine.py` docstring). Starting settings to tune: real coding, arithmetic crossover, gaussian or creep mutation,
ascending rate, crossover fraction 0.8, tournament 3, shift-linear scaling, `ayad` penalty, population � 2 x the variables, Monte Carlo
`restarts` over seeds to report robustness. Use `uncertainty` + `mc_samples` for robust design under noisy inputs.

## Illustrative micro-example (speech, preset quick, N = 4, G = 2)
- Gen 0: four strategies (statistic hook / story hook / question hook / bold claim), formality 2-5.
- Panel K = 2 (specialist, public). Ranking: story (7.6, std 0.3), statistic (7.4, std 1.4), and so on.
- Variation: heuristic(story  statistic) on the core message plus creep(formality -1) gives a child that keeps the story's warmth and adds one hard number.
- Gen 1 best 8.2, feasible, so stop at G = 2. Deliver the winner and the runner-up, with the lineage line "story-led, statistic in paragraph 2".
