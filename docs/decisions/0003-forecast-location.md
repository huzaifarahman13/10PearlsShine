# Decision 0003: forecast location

- Status: accepted
- Date: 2026-12-13
- Context: the internship forecast is for one city and the student selected Islamabad.
- Decision: use Islamabad, Pakistan. Use the city center as the initial geospatial point and Asia/Karachi as the timezone. Verify the provider-resolved coordinates and API field mapping during source setup.
- Consequences: time alignment, dashboard labels, ingestion, and historical backfill use the same configured location.
