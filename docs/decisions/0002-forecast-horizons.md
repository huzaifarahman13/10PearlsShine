# Decision 0002: forecast horizons

- Status: accepted
- Date: 2026-12-13
- Context: the portal asks for targets shifted 24 hours ahead and a 24-hour forecast; the student selected 24 hourly forecast points for the coming day.
- Decision: train or otherwise produce direct hourly horizons +1 through +24. Include the +24 target to satisfy the specified 24-hour shift. Treat the latest 24 hours as inference-only where full labels are unavailable. For each forecast target time T, use the observed value at T-24h as the seasonal-naive baseline.
- Consequences: the dashboard can show a full hourly curve. Evaluation must report metrics per metric and horizon so weak short- and long-range performance is visible.
