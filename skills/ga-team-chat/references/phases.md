# GA Team phases

The Router leads. Each role sees only the inputs it needs and can raise an evidence or constraint issue to the Router. In the chat edition one assistant performs the roles sequentially.

```mermaid
flowchart TD
    U[User brief] --> P0[Router discovers context and baseline]
    P0 --> Q[Guided multiple-choice rounds]
    Q --> P1[Encoder reformulates and sizes the run]
    P1 --> A{Gate A: approve Problem Card}
    A -- Revise --> P1
    A -- Text --> P2[Populator drafts a diverse first generation]
    A -- Numeric --> N[Validate spec and run bounded engine loop]
    P2 --> P3[Selector scores, checks constraints and chooses parents]
    P3 --> P4{Continue within approved limits?}
    P4 -- Yes --> P5[Variation recombines, mutates and repairs]
    P5 --> P7[Optional surrogate and population replacement]
    P7 --> P3
    P4 -- Stop --> P8[Final acceptance check against baseline]
    N --> P8
    P8 --> P9[Router delivers result or documented shortfall]
    P9 --> P10[Dreamer proposes lessons and records a portable ledger]
```

- The Problem Card governs text and numeric runs alike. An approved run proceeds without a pause at each generation.
- At final validation, use any approved budget left when a failure is repairable. If validation still fails, report the shortfall and next step.
- Gate B reserves permanent actions to the user. No separate command is needed to receive the ledger.

