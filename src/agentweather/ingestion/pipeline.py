"""Collect completed UTC hours and store provider readings and derived features."""
from __future__ import annotations

import argparse
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from agentweather.config import Settings
from agentweather.ingestion.features import add_rolling_features, add_time_features
from agentweather.ingestion.fusion import align_hourly_sources
from agentweather.ingestion.impute import fill_short_weather_gaps
from agentweather.sources import open_meteo, openweather
from agentweather.sources.http import ProviderError
from agentweather.storage.hopsworks import (
    INGESTION_GROUP_VERSION, FeatureStoreConfigurationError, HopsworksStore, read_query,
)


WEATHER_FIELDS = tuple(open_meteo.FIELD_MAP.values())
AIR_FIELDS = (
    "aqi_openweather_1_5", "pm2_5_ug_m3", "pm10_ug_m3", "co_ug_m3",
    "no_ug_m3", "no2_ug_m3", "o3_ug_m3", "so2_ug_m3", "nh3_ug_m3",
)
LOOKBACK_HOURS = 26
LIVE_WRITE_HOURS = 96
BACKFILL_CHUNK_DAYS = 28
AIR_REQUEST_HOURS = 12
HOUR = pd.Timedelta(hours=1)


@dataclass(frozen=True)
class Location:
    id: str
    latitude: float
    longitude: float

    @classmethod
    def resolve(cls, settings: Settings) -> Location:
        latitude, longitude = settings.latitude, settings.longitude
        if latitude is None or longitude is None:
            if latitude is not None or longitude is not None:
                raise ValueError("Set both CITY_LAT and CITY_LON or leave both blank.")
            latitude, longitude = open_meteo.resolve_city(
                settings.city_name, settings.city_country_code
            )
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("City coordinates are outside the valid latitude/longitude range.")
        slug = "_".join(settings.city_name.casefold().split())
        return cls(f"{slug}_{settings.city_country_code.lower()}", latitude, longitude)


@dataclass
class Batch:
    weather: pd.DataFrame
    air: pd.DataFrame
    features: pd.DataFrame

    def missing_only(self, store: HopsworksStore) -> Batch:
        """Repair each group independently after delayed or partially committed runs."""
        frames = []
        for rows, suffix in ((self.weather, "weather_raw"), (self.air, "air_raw"),
                             (self.features, "hourly")):
            if rows.empty:
                frames.append(rows)
                continue
            group = store.feature_store.get_feature_group(
                name="agentweather_" + suffix, version=INGESTION_GROUP_VERSION
            )
            if group is None:
                frames.append(rows)
                continue
            since = int(rows.timestamp.min().timestamp() * 1000)
            # Ingestion time is always at or after a completed observation.
            saved = read_query(group.filter(group["ingested_at_ms"] >= since))
            saved = saved.loc[saved.location_id == rows.location_id.iloc[0]]
            saved = saved.assign(timestamp=pd.to_datetime(saved.timestamp, utc=True))
            replace = ~rows.timestamp.isin(saved.timestamp)
            if suffix != "hourly":
                metrics = AIR_FIELDS if suffix == "air_raw" else WEATHER_FIELDS
                columns = [key for key in metrics if key in saved and key in rows]
                if columns:
                    old_complete = saved.groupby("timestamp")[columns].count().gt(0)
                    old_present = old_complete.reindex(rows.timestamp, fill_value=False)
                    old_present.index = rows.index
                    new_present = rows[columns].notna()
                    improved = (~old_present & new_present).any(axis=1)
                    regressed = (old_present & ~new_present).any(axis=1)
                    replace |= improved & ~regressed
            if suffix == "hourly":
                quality_flags = [
                    col for col in rows if col.endswith(("_missing", "_imputed")) and col in saved
                ]
                if quality_flags:
                    prior = saved.set_index("timestamp")[quality_flags].reindex(rows.timestamp)
                    prior.index = rows.index
                    old_flags = prior.eq(True)
                    new_flags = rows[quality_flags].eq(True)
                    improved = (old_flags & ~new_flags).any(axis=1)
                    regressed = (~old_flags & new_flags).any(axis=1)
                    replace |= improved & ~regressed
            frames.append(rows.loc[replace].copy())
        return Batch(*frames)

    def write(self, store: HopsworksStore) -> None:
        keys = ["location_id", "timestamp"]
        def submit(frame, name, primary_key, description):
            if frame.empty:
                return None
            ingested = pd.to_datetime(frame["ingested_at"], utc=True)
            epoch_ms = ingested.astype("datetime64[ns, UTC]").astype("int64") // 1_000_000
            return store.write_frame(
                frame.assign(ingested_at_ms=epoch_ms), name=name, primary_key=primary_key,
                event_time="timestamp", precombine_key="ingested_at_ms",
                description=description, version=INGESTION_GROUP_VERSION, wait=False,
            )

        raw = {}
        for frame, name, primary_key, description in (
            (self.weather, "agentweather_weather_raw", [*keys, "source"], "Provider weather records"),
            (self.air, "agentweather_air_raw", [*keys, "source"], "Provider air pollution records"),
        ):
            if not frame.empty:
                raw[name] = submit(frame, name, primary_key, description)
        store.wait_for_writes(raw)

        # Keep labels visible before committing new feature hours.
        if not self.features.empty:
            name = "agentweather_hourly"
            job = submit(self.features, name, keys, "Aligned hourly features")
            store.wait_for_writes({name: job})


def collect(
    settings: Settings,
    location: Location,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    historical: bool,
    store: HopsworksStore | None = None,
) -> Batch:
    """Build [start, end) with an extra lookback for rolling features."""
    if not settings.openweather_api_key:
        raise ValueError("Set OPENWEATHER_API_KEY in the local .env.")
    read_start = start - LOOKBACK_HOURS * HOUR
    weather_args = (location.latitude, location.longitude)
    try:
        if historical:
            weather_payload = open_meteo.fetch_weather_history(
                *weather_args, read_start.date().isoformat(), (end - HOUR).date().isoformat()
            )
            weather_source = "open_meteo_historical_forecast"
        else:
            past_hours = int((end - read_start) / HOUR) + 1
            weather_payload = open_meteo.fetch_hourly_forecast(
                *weather_args, forecast_hours=1, past_hours=past_hours
            )
            weather_source = "open_meteo_forecast"
        weather_records = open_meteo.hourly_records(
            weather_payload, location_id=location.id, source=weather_source,
        )
    except ProviderError as exc:
        raise ProviderError(f"Open-Meteo: {exc}") from None

    try:
        air_records = _collect_air(settings, location, read_start, end, store)
    except ProviderError as exc:
        raise ProviderError(f"OpenWeather air pollution: {exc}") from None

    weather = _source_frame(weather_records, WEATHER_FIELDS, read_start, end, "Open-Meteo")
    air = _source_frame(air_records, AIR_FIELDS, read_start, end, "OpenWeather air pollution")
    if not historical:
        latest = end - HOUR
        if not ((weather.timestamp.eq(latest) & weather.temperature_c.notna()).any()
                and (air.timestamp.eq(latest) & air.aqi_openweather_1_5.notna()).any()):
            raise ProviderError(f"Weather or AQI is missing for the completed hour {latest}.")
    return build_batch(settings, location, weather, air, start, end)


def build_batch(settings, location, weather, air, start, end):
    """Align source records and compute features with the normal pipeline."""
    read_start = start - LOOKBACK_HOURS * HOUR
    fused = align_hourly_sources(
        weather.drop(columns=["reported_at"]).to_dict("records"),
        air.drop(columns=["reported_at"]).to_dict("records"),
    )
    grid = pd.date_range(read_start, end, freq="h", inclusive="left", name="timestamp")
    fused = fused.set_index("timestamp").reindex(grid).reset_index()
    fused["location_id"] = location.id
    for field in (*WEATHER_FIELDS, *AIR_FIELDS):
        fused[field] = pd.to_numeric(fused[field], errors="coerce").astype("float64")
    for field in ("weather_fetched_at", "air_fetched_at"):
        fused[field] = pd.to_datetime(fused[field], utc=True)
    for field in ("weather_source", "air_source"):
        fused[field] = fused[field].astype(object).where(fused[field].notna(), None)

    features = add_rolling_features(
        add_time_features(fill_short_weather_gaps(fused), timezone=settings.city_timezone)
    )
    finished = pd.Timestamp.now(tz="UTC")
    for frame in (weather, air, features):
        frame["latitude"] = location.latitude
        frame["longitude"] = location.longitude
        frame["ingested_at"] = finished
    return Batch(*(_window(frame, start, end) for frame in (weather, air, features)))


def _air(location: Location, key: str, missing: pd.DatetimeIndex) -> list[dict]:
    # Work from newest to oldest. A timeout on yesterday must not stall today.
    readings = {}
    pending = missing
    while len(pending):
        last = pending[-1]
        first = last
        while first - HOUR in pending and last - first < (AIR_REQUEST_HOURS - 1) * HOUR:
            first -= HOUR
        try:
            payload = openweather.fetch_history(
                location.latitude, location.longitude, key, first.to_pydatetime(),
                (last + HOUR - pd.Timedelta(seconds=1)).to_pydatetime(),
            )
            for row in openweather.hourly_records(payload, location_id=location.id):
                hour = pd.Timestamp(row["timestamp"])
                if first <= hour <= last and row["aqi_openweather_1_5"] in range(1, 6):
                    readings[hour] = row
        except ProviderError as exc:
            print(f"::warning::OpenWeather {first} to {last} unavailable ({exc}).")
            break
        pending = pending[pending < first]
    remaining = missing.difference(list(readings))
    if len(remaining):
        try:
            backup = open_meteo.air_estimates(location, remaining)
            readings.update(backup)
            print(f"::warning::Using {len(backup)} CAMS pollutant estimates on the 1-5 scale.")
        except ProviderError as exc:
            print(f"::warning::CAMS unavailable ({exc}). Retaining gaps in history.")
    return list(readings.values())


def _collect_air(
    settings: Settings, location: Location, start: pd.Timestamp, end: pd.Timestamp,
    store: HopsworksStore | None,
) -> list[dict]:
    """Reuse stored readings and fetch only absent hours in small requests."""
    cached: list[dict] = []
    saved_hours = pd.DatetimeIndex([], tz="UTC")
    if store is not None:
        group = store.feature_store.get_feature_group(
            name="agentweather_air_raw", version=INGESTION_GROUP_VERSION
        )
        if group is not None:
            since = int(start.timestamp() * 1000)
            rows = read_query(group.filter(group["ingested_at_ms"] >= since))
            rows = rows.loc[rows.location_id.eq(location.id)].copy()
            rows["timestamp"] = pd.to_datetime(rows.timestamp, utc=True)
            rows = _window(rows, start, end)
            rows = rows.sort_values("ingested_at_ms").drop_duplicates("timestamp", keep="last")
            # Empty AQI entries are not reusable readings. Ask the provider again.
            rows = rows.loc[rows.aqi_openweather_1_5.notna()]
            saved_hours = pd.DatetimeIndex(rows.timestamp)
            columns = ["location_id", "timestamp", "source", "fetched_at", *AIR_FIELDS]
            cached = rows[columns].to_dict("records")

    requested = pd.date_range(start, end, freq="h", inclusive="left")
    missing = requested.difference(saved_hours)
    received = _air(location, settings.openweather_api_key, missing)
    print(f"Air history: {len(cached)} stored, {len(received)} fetched "
          f"for {len(missing)} missing input hours.", flush=True)
    return cached + received


def _source_frame(
    records: list[dict],
    fields: tuple[str, ...],
    start: pd.Timestamp,
    end: pd.Timestamp,
    provider: str,
) -> pd.DataFrame:
    if not records:
        raise ProviderError(f"{provider} returned no hourly records.")
    frame = pd.DataFrame.from_records(records)
    frame["reported_at"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame["timestamp"] = frame["reported_at"].dt.floor("h")
    frame["fetched_at"] = pd.to_datetime(frame["fetched_at"], utc=True)
    for field in fields:
        frame[field] = pd.to_numeric(frame[field], errors="coerce").astype("float64")
    frame = _window(frame, start, end)
    if frame.empty:
        raise ProviderError(f"{provider} returned no hourly records in the requested window.")
    return frame


def _window(frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    return frame.loc[frame["timestamp"].ge(start) & frame["timestamp"].lt(end)].copy()


def _backfill_windows(start: date, end: date) -> Iterator[tuple[pd.Timestamp, pd.Timestamp]]:
    """Convert inclusive UTC date arguments to half-open chunks."""
    stop = end + timedelta(days=1)
    while start < stop:
        next_start = min(start + timedelta(days=BACKFILL_CHUNK_DAYS), stop)
        yield pd.Timestamp(start, tz="UTC"), pd.Timestamp(next_start, tz="UTC")
        start = next_start


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Fetch data and build features without writing.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("hourly", help="Repair missing records in the last 96 completed UTC hours.")
    history = commands.add_parser("backfill", help="Ingest a range of completed UTC dates.")
    history.add_argument("--start", required=True, type=date.fromisoformat)
    history.add_argument("--end", required=True, type=date.fromisoformat)
    args = parser.parse_args()

    now_hour = pd.Timestamp.now(tz="UTC").floor("h")
    if args.command == "backfill":
        if args.start > args.end or args.end >= now_hour.date():
            parser.error("Use an ordered range ending before today's UTC date.")
        windows = _backfill_windows(args.start, args.end)
    else:
        windows = iter([(now_hour - LIVE_WRITE_HOURS * HOUR, now_hour)])

    try:
        settings = Settings.from_env()
        location = Location.resolve(settings)
        store = None
        for start, end in windows:
            if not args.dry_run and store is None:
                store = HopsworksStore.connect(settings)
                if os.getenv("AGENTWEATHER_STORAGE") == "parquet" and args.command == "hourly":
                    from agentweather.ingestion.live import refresh
                    refresh(store, settings)
                    return
            historical = args.command == "backfill"
            batch = collect(settings, location, start, end, historical=historical,
                            store=None if historical else store)
            if store is not None:
                if not historical:
                    batch = batch.missing_only(store)
                batch.write(store)
                # Preserve the completed hour captured before network calls across CI steps.
                if args.command == "hourly" and os.getenv("GITHUB_ENV"):
                    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
                        print(f"AGENTWEATHER_ORIGIN={(end - HOUR).isoformat()}", file=env)
            print(
                f"{start.isoformat()} to {end.isoformat()} (end excluded): "
                f"{len(batch.weather)} weather, {len(batch.air)} air, "
                f"{len(batch.features)} feature rows {'prepared' if args.dry_run else 'written'}."
            )
    except (ProviderError, FeatureStoreConfigurationError, ValueError) as exc:
        parser.exit(1, f"Ingestion failed: {exc}\n")


if __name__ == "__main__":
    main()
