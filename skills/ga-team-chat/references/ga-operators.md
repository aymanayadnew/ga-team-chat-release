# GA operator catalogue

Use these as starting options, then select and test settings against the actual problem. The bundled implementation is `scripts/ga_engine.py`.

## Loop
Represent candidate solutions; evaluate the objective and hard constraints; apply a penalty where specified; select parents; cross and mutate compatible genes; retain approved elites; repeat until the agreed target, stall rule or budget cap.

## Representation
| Kind | Good fit | Watch for |
| --- | --- | --- |
| Binary | yes/no choices and coded levels | adjacent values can differ in several bits |
| Gray | ordered levels | redundant states when levels are not a power of 2 |
| Real | continuous ranges | use operators and bounds that suit real values |
| Order | routes and section sequences | preserve a valid permutation |

## Crossover
| Operator | Use |
| --- | --- |
| Single point, two point, scattered | exchange discrete blocks or genes |
| Intermediate, arithmetic | blend real-valued parents |
| Heuristic | extend from one real-valued parent toward a preferred direction |
| Staggered | alternate blocks and averages |

A crossover fraction of 0.8 is an initial setting to test, not a universal optimum.

## Mutation
| Operator | Use |
| --- | --- |
| Bitwise or random reset | change a choice or generate a fresh value |
| Swap, invert, scramble | reorder a valid sequence |
| Creep | make a small step in an ordered range |
| Gaussian | perturb a real value, then repair bounds |

A mutation rate should be tuned to population size, diversity and the evaluation budget. A rate of zero removes this source of variation.

## Scaling and selection
Rank scaling reduces sensitivity to wide score gaps; proportional scaling preserves differences; shift-linear scaling limits dominance by a single candidate. Tournament selection is a practical default, with tournament size 2 to 4 to test. Roulette, stochastic uniform and remainder selection are alternatives.

## Constraint handling
Static, dynamic, adaptive and self-adaptive penalties are available. The engine retains `ayad` as the name of one normalized adaptive penalty option for compatibility with its input format. Record hard violations separately from the objective. Recheck the winning candidate against original constraints, whatever penalty is selected.

## Population and uncertainty
Population size and iteration count depend on decision variables, feasible-space complexity, evaluation cost and uncertainty. Test several seeds when results matter. Monte Carlo input samples and seed restarts answer different questions: the first probes uncertain inputs; the second probes search stability. Sub-populations and optional surrogate screening add cost and need validation against the true objective.
