# Working in this repo

## Use subagents

Delegate to subagents by default; keep the main session for decisions and for talking to the owner.

- Fact-finding goes to a subagent: reading issues and their comments, searching the repo, inspecting exports or inventories, reading docs, checking live sites or dashboards. Ask for the conclusion, not the raw output.
- Independent pieces of work run as parallel subagents in one message.
- Research tickets are resolved by a subagent that runs the `research` skill.
- Do the work inline only when it is a single lookup whose target is already known.

## Decisions

Put decisions that belong to the owner through the question dialog (AskUserQuestion), not prose question rounds.
