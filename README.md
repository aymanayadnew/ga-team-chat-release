# GA Team Chat

GA Team Chat helps you compare competing solutions to a real decision. It starts with open questions and guided choices, turns your answers into a problem card, then generates, scores, improves, and checks candidates within an agreed budget.

Try it with: "Use GA Team to compare 3 ways to allocate a limited budget. Ask me for the constraints and success criteria first."

It supports text and numeric decisions. The numeric engine is a Python standard-library script in `skills/ga-team-chat/scripts/ga_engine.py`; the process and references are included in the skill folder. It is a decision aid, not a substitute for evidence or professional judgment.

## Get started

1. Download the repository ZIP from GitHub's **Code  Download ZIP** menu.
2. In ChatGPT, use **Plugins  Skills  Add  Upload from your computer** when skill upload is available to your account. Package the `skills/ga-team-chat` folder as a ZIP if the upload flow requests a skill archive. ChatGPT scans uploaded skills before use. [OpenAI's skill instructions](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) describe current availability.
3. In a local Codex setup that supports skills, place the `skills/ga-team-chat` folder in your configured skills directory. Keep the references and script alongside `SKILL.md`.
4. Start with "Use GA Team for [your decision]". It will ask for missing inputs before running a comparison.

This download is a portable copy of the skill and plugin files. It is **not** a public one-click install link to Ayman Ayad's private ChatGPT plugin. Feature availability depends on your ChatGPT/Codex account and environment. Python 3.8+ is needed to run the numeric engine locally.

## What happens

Open questions  guided choices  an optimization plan for approval  competing candidates  common scoring and constraint checks  improvement within the agreed limit  a validated recommendation and trade-offs.

The seven review roles are perspectives in one assistant workflow, not seven separate models or a claim of independent human review. Numeric runs use the bundled engine when available; qualitative scoring remains a structured judgment.

Numeric objectives and constraints use formulas such as `cost + 2 * trips`, `sum(x)` and `max(0, demand - supply)`. Formulas accept variables, arithmetic, comparisons, indexing and named math functions. Review the formulas and run limits before starting a numeric run.

## License

Free for individual use in your own work, including professional work. Redistribution and public hosting require written permission. See [LICENSE](LICENSE).

Created by Ayman Ayad. [Personal website](https://www.aymanayad.com/).
