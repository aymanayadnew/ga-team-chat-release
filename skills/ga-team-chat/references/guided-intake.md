# Guided intake and run planning

This workflow adapts AI Team Architect's focus on decision-changing questions, one team lead, explicit handoffs, a measurable quality gate and a concrete launch step.

## Ask open questions first

Use up to five core questions about gaps that change the decision. Usually two or three suffice. Adapt these prompts to the brief.

- What decision do you need to make, who will use the result, and by when?
- What happens today? What evidence or baseline can we compare against?
- What outcome would make the change worth implementing, and how would you measure it?
- Which decisions can change, and what is fixed by cost, capacity, policy, format or other limits?
- What resources, evidence or implementation conditions could change which option is viable?

Reflect back the goal and baseline in one or two sentences before configuring the search. If the premise conflicts with the evidence, ask for clarification. Say when a baseline is unavailable.

## Offer short, context-specific MCQ rounds

Ask only for material unresolved choices. Group up to four related questions per turn and keep IDs stable across rounds. Each question should offer two or three meaningful choices, state a recommendation and its consequence, and allow a custom value or free-text answer. Use plain-language labels with the GA setting in parentheses if useful. Example reply format: `1B, 2A, 3 custom: cap at 20 staff-hours`. Use a choice control if available in the host. Otherwise use numbered chat questions. Carry new answers forward and ask about unresolved dependencies only.

Use the topics below to cover the whole plan. For technical settings with an obvious recommendation, offer an operator bundle with a custom override. Display every effective choice in the card, including settings delegated to the tool.

| Topic | Tailor choices to the problem | Record on the card |
|---|---|---|
| Q1 Decision and variable bounds | Explore a small set of named strategies, tune amounts inside confirmed limits, or compare sequences | Mode, variables and types, units, fixed items, bounds, allowed evidence and horizon |
| Q2 Success and trade-offs | Prioritize the primary outcome, balance outcomes with agreed weights, or minimize cost while meeting a minimum quality level | Baseline, objective direction, measurable formula or weighted anchored rubric, target, acceptance owner when known |
| Q3 Constraints and consequences | Separate non-negotiable checks from preferences. Choose repair/retry or discard for hard breaches and a scoring treatment for soft preferences | Hard checks, tolerances and evidence, soft trade-offs, repair rule, penalty family and coefficients if used |
| Q4 Uncertainty | Compare named scenarios or readers, simulate numeric uncertainty when inputs support it, or evaluate deterministically | Inputs, evidence, scenarios or panel size, sample count and risk coefficient, seed plan and independent validation |
| Q5 How to explore | Preserve proven blocks, blend tunable settings, or explore more diverse changes | Coding, crossover and fraction, mutation and its rate basis, selection and pressure, scaling, elitism, optional surrogate and diversity response |
| Q6 Run depth | Cover more alternatives per round, refine for more rounds, or spend more of the budget on evaluation and validation | Effective population, scored populations including generation 0, evaluation/time cap, stall rule, target and validation reserve |

User-confirmed limits take precedence. Do not infer a hard constraint or credible probability distribution from a preferred option. Treat unanswered technical tuning choices as recommendations for the card and unresolved facts as gaps.

## Map choices to a runnable Problem Card

Start with "Choose [decision] for [context] to improve [metric] from [baseline] to [target], within [hard limits]." Then record:

1. **Search space.** Variables, type, levels/ranges, unit and which genes can change. Separate small numeric domains from text choices and physical bounds from preferences. Check that supplied evidence and constraints permit a meaningful search. Use descriptive numeric identifiers such as `staff_hours`; the engine reserves `x` for the vector of values.
2. **Fitness.** In text mode use a 0-10 rubric with anchors at 3, 6 and 9, weights totaling 1, and the same panel for each candidate. Compute the weighted total per reader and use mean minus the risk coefficient times population standard deviation. In numeric mode define the formula, units, whether to maximize or minimize and how it is evaluated. Use a comparable baseline whenever available.
3. **Feasibility, penalties and repair.** Specify boundary handling such as rejection, clamp or reflect when suitable. Define each hard check and normalize violation sizes when units differ. Text violation inputs are in [0, 1], with 0 meaning satisfied. Fold soft preferences into fitness. Use a named penalty, such as the default `ayad`, for search pressure. Keep a separate pass/fail check for hard constraints, even when a candidate ranks well.
4. **Uncertainty.** Treat modeled readers as qualitative sensitivity checks. For a numeric Monte Carlo proposal, give the distribution, parameters with units, sample size, seed and source for each uncertain input, plus the consequence of risk aversion. The bundled numeric engine applies independent Gaussian perturbations to non-choice variables and takes `mc_samples` draws per candidate when `uncertainty` is configured. Its robustness is mean plus a standard-deviation penalty in minimization sense. Check whether Gaussian tails and perturbed values outside nominal bounds are meaningful. If the model needs other distributions, correlated inputs or a chance constraint, plan an explicit external validation if executable or disclose the limitation. Average sampled violation is not a probability. Seed restarts measure search stability.
5. **Operators.** Give a reason for the coding, crossover, mutation and selection. In text mode, exchange sections for structure, blend tone for continuous choices, use creep for ordinal levels, and swap or invert for ordering. Default text selection is a size-2 tournament with rank scaling, crossover fraction 0.8, and mutation increasing from one to two editable loci per mutation event as generations progress, capped by the number available. A low-diversity response can substitute a novel strategy within the same slots. For numeric real-coded settings, arithmetic crossover, Gaussian mutation, a size-3 tournament and shift-linear scaling are a starting point. Use compatible operators for binary or Gray coding. Keep fixed inputs out of mutation. State any coefficients, selection pressure and elite count.
6. **Budget and stopping.** Include effective population, scored rounds, seed count, evaluation effort, cap, validation reserve, success target and stall rule. The default text presets are quick (4/2/2/1), standard (6/3/3/1) and deep (8/4/4/2) for population, scored rounds, panel and elite. Prefer standard for ordinary text tasks and quick for a short mobile exchange. Default text stall is less than 0.2 points improvement between comparable feasible scores once enough rounds have elapsed to measure it. For numeric planning estimate the effective population with one island as at least 4 and, for fewer than 50 variables, at least twice the number of variables when the engine raises it. Keep the elite count below the effective population. Set explicit numeric caps and reserve budget for checking the winner. Use a custom stop expression only with supported metrics and an explicit cap.
7. **Acceptance and handoff.** State who or what checks the final candidate, the acceptance threshold against the baseline, the skeptical check or holdout, unresolved evidence, and what the final recommendation must contain. The Router asks for Gate A approval before the team generates or scores candidates.

## Size the run from actual review effort

- Choose a larger population to represent more distinct strategies, interacting levers or important levels. Choose more rounds when useful candidates can be refined incrementally. Keep the population size the same within an approved run unless the card allows a change.
- Estimate text scoring effort as `N x G x K x criteria`. Add the shortlist size x final panel size x criteria, including a baseline if evaluated in the final pass. Reserve capacity for any repairs the card allows.
- Estimate engine objective calls as `effective population x G x effective samples x total seeds`. Use one sample for deterministic evaluation. With one island, this is the search ceiling before separate validation. For a configured multi-island run use `islands x max(4, floor(adjusted population / islands))` as effective population. Count the primary run among total seeds and reserve capacity for separate checks.
- Compare the estimate with the available review or compute budget and name the trade-off. If it is tight, narrow the search space, use fewer rounds or stage the scope. Keep the hard limits. If nothing viable fits, ask for a revised cap or scope.
- Track the best feasible result, diversity and evaluations used. Run automatically after approval through the declared stop rule. A feasible target may end early. A stall, infeasibility or exhausted budget may leave a best-so-far result. State the evidence and shortfall and request a new scope or cap only if further work needs it.

## Worked intake fragment

For a staff-training plan, suppose the user says that the current session is 120 minutes, practice is limited and only one facilitator is available. Ask whether success is primarily completion rate, practical transfer, or a balanced rubric. Ask whether room and technology are fixed if the brief leaves that open. Offer standard exploration or a deeper run with extra review. If the user chooses practical transfer and standard, encode module order and activity mix as mutable, treat 120 minutes and one facilitator as hard limits, and propose practical transfer as the highest-weight criterion with named 3/6/9 anchors. Use order-safe crossover and swap for sequence, and blend and small nudges for activity mix. With three criteria, the exploration estimate is 6 x 3 x 3 x 3 = 162 criterion scores before final validation. Submit that card for approval.

For a numeric case with four adjustable variables and a budget of 500 objective calls, reserve 20 calls for independent checks. A one-island population of 12, ten rounds, four uncertainty draws and one seed uses at most 480 search calls. If seed stability matters more than per-candidate precision, offer two seeds and two draws at the same search cost, and explain that two draws give a weak uncertainty estimate. Offer a smaller, better-sampled pilot when the acceptance decision depends on precise uncertainty estimates.

