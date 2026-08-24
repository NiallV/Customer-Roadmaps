# Customer-Roadmaps

This repository contains the solution architecture and working prototype for a Customer-Specific Roadmap Intelligence system built for Taxamo product management. The system generates personalised, evidence-backed product roadmaps for individual accounts by joining Salesforce commercial records with Jira delivery data through a governed capability model.

The architecture document describes the full design; the prototype in `prototype/` is a runnable implementation you can hand directly to engineers. It operates entirely on committed fixture data with no connection to live systems.

## Contents

| File / Folder | What it is |
|---|---|
| [`Customer-Specific Roadmap Intelligence - Solution Architecture.md`](Customer-Specific%20Roadmap%20Intelligence%20-%20Solution%20Architecture.md) | Full solution architecture document |
| [`prototype/`](prototype/) | Working MVP prototype — runs with a single command, no API keys needed |
| [`prototype/README.md`](prototype/README.md) | Quickstart, architecture map, and engineer connection guide |

## Get started

```bash
cd prototype/
pip install -r requirements.txt
cd src/
python -m roadmap accounts
python -m roadmap roadmap --account ACC-001
```

See [`prototype/README.md`](prototype/README.md) for the full guide.
