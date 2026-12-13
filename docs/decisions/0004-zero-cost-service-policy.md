# Decision 0004: zero-cost service policy

- Status: accepted
- Date: 2026-12-13
- Context: the student requires a no-payment design and wants to avoid expiring trials.
- Decision: use Open-Meteo's free non-commercial API for hourly weather and weather history, with attribution and request limits respected. Use the OpenWeather Free plan Air Pollution API for AQI rather than One Call pay-per-call or the six-month student package. Use Hopsworks Free for the required store and registry. Use GitHub Free and standard Linux Actions only. Do not add a payment method for Actions; if one is already attached, enable a budget that stops Actions at the included quota before scheduling workflows. Use Streamlit Community Cloud for the dashboard, accepting that inactive apps sleep. Do not require a hosted LLM; alerts and reports use deterministic templates, while the LangGraph agent nodes remain.
- AQICN: keep its adapter optional and disabled for retention until the mentor confirms whether the API terms allow the required storage and public dashboard use. Its published terms restrict cached or archived redistribution and can change.
- Operational guardrails: monitor API and Actions usage, schedule ingestion away from the start of the hour, avoid billable product tiers, and design retries/backfill for delayed or missed runs. When Actions quota is exhausted with no payment method on file, workflows may stop until the next allowance reset.
- Consequences: this is intended to cost $0 under current published free terms, but providers can change quotas, terms, or availability. No hosted free service is guaranteed forever or guaranteed to stay awake.
