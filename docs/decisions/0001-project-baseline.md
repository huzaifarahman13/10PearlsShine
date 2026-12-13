# Decision 0001: project baseline

- Status: proposed
- Date: 2026-12-13
- Context: the portal names required technologies and deliverables but leaves location, forecast shape, provider access, hazard thresholds, and deployment details open.
- Decision: target the portal technology families; isolate providers behind adapters; freeze the data contract before implementation; keep credentials in environment variables and hosted secrets; preserve raw data and quality/fallback events.
- Consequences: later stages can progress without provider details leaking across modules. Open decisions are listed in docs/ARCHITECTURE.md.
