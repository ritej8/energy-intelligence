"""PostgreSQL-backed replay worker with resumable, timestamp-aligned batches."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.db.models import (
    HourlyReading,
    SimulationRun,
    SimulationRunBuilding,
    SimulationScore,
    SimulationSkip,
)
from backend.app.db.session import get_engine
from backend.app.services.simulation_features import MODEL_FEATURES, generate_building_features
from backend.app.services.simulation_model import SimulationModel, SimulationModelError, load_simulation_model
from backend.app.services.simulation_aggregation import (
    SimulationAggregationError,
    persist_simulation_aggregates,
)
from backend.app.services.replay_lock import WORKER_APPLICATION_NAME, WORKER_LOCK_ID

LOGGER = logging.getLogger(__name__)
FEATURE_PREPROCESSING_VERSION = "energyguard-features-v1"
FEATURE_HISTORY_HOURS = 840
IDLE_POLL_SECONDS = 0.5
SUPPORTED_SPEEDS = (1, 5, 10, 60)


class ReplayRunError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class RunSnapshot:
    simulation_run_id: int
    source_run_id: int
    period_start: datetime
    period_end: datetime
    speed: int
    last_processed_ts: datetime | None
    processed_measurements: int
    total_measurements: int
    model_sha256: str | None
    feature_names: tuple[str, ...] | None


def prepare_replay_features(
    readings_by_building: dict[int, pd.Series],
    period_start: datetime,
    period_end: datetime,
    last_processed_ts: datetime | None = None,
) -> pd.DataFrame:
    if period_start > period_end:
        raise ReplayRunError("invalid_period", "Simulation period_start must not be after period_end.")
    if _floor_hour(period_start) != period_start or _floor_hour(period_end) != period_end:
        raise ReplayRunError("invalid_period", "Simulation period bounds must be aligned to whole hours.")
    if last_processed_ts is not None and _floor_hour(last_processed_ts) != last_processed_ts:
        raise ReplayRunError("invalid_cursor", "Simulation last_processed_ts must be aligned to a whole hour.")

    frames: list[pd.DataFrame] = []
    for building_id, readings in sorted(readings_by_building.items()):
        if readings.empty:
            continue
        try:
            generated = generate_building_features(readings)
        except (TypeError, ValueError) as exc:
            raise ReplayRunError(
                "feature_generation_failed",
                f"Could not generate features for building {building_id}: {exc}",
            ) from exc

        measured_times = readings.index[
            (readings.index >= period_start)
            & (readings.index <= period_end)
        ]
        if last_processed_ts is not None:
            measured_times = measured_times[measured_times > last_processed_ts]
        if len(measured_times) == 0:
            continue

        part = generated.loc[
            measured_times,
            [*MODEL_FEATURES, "feature_valid", "invalid_features"],
        ].copy()
        part["building_id"] = building_id
        part.index.name = "timestamp"
        frames.append(part)

    if not frames:
        index = pd.MultiIndex.from_arrays([[], []], names=["timestamp", "building_id"])
        return pd.DataFrame(
            columns=[*MODEL_FEATURES, "feature_valid", "invalid_features"],
            index=index,
        )

    return (
        pd.concat(frames)
        .reset_index()
        .set_index(["timestamp", "building_id"])
        .sort_index()
    )


def _floor_hour(value: datetime) -> datetime:
    return value.replace(minute=0, second=0, microsecond=0)


class ReplayWorker:
    def __init__(
        self,
        engine: Engine,
        model: SimulationModel,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.engine = engine
        self.model = model
        self.clock = clock
        self.sleep = sleep

    def run_forever(self) -> None:
        lock_connection = self._acquire_worker_lock()
        LOGGER.info(
            "Replay worker started with model %s (%s).",
            self.model.name,
            self.model.model_sha256,
        )
        try:
            while True:
                simulation_run_id = self._next_running_run_id()
                if simulation_run_id is None:
                    self.sleep(IDLE_POLL_SECONDS)
                    continue
                self.process_run(simulation_run_id)
        finally:
            try:
                lock_connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_id)"),
                    {"lock_id": WORKER_LOCK_ID},
                )
                lock_connection.commit()
            finally:
                lock_connection.close()

    def process_run(self, simulation_run_id: int) -> None:
        try:
            snapshot, readings_by_building, remaining_count = self._load_run_data(simulation_run_id)
            if snapshot is None:
                return
            self._verify_model_version(snapshot)
            prepared = prepare_replay_features(
                readings_by_building,
                snapshot.period_start,
                snapshot.period_end,
                snapshot.last_processed_ts,
            )
            if len(prepared) != remaining_count:
                raise ReplayRunError(
                    "source_readings_changed",
                    "The replay source measurements changed after the simulation was created.",
                )
            self._process_timeline(snapshot, prepared)
        except ReplayRunError as exc:
            self._mark_failed(simulation_run_id, exc.code, str(exc))
            LOGGER.error(
                "Replay run %s failed (%s): %s",
                simulation_run_id,
                exc.code,
                exc,
                exc_info=True,
            )
        except SimulationModelError as exc:
            self._mark_failed(simulation_run_id, "inference_failed", str(exc))
            LOGGER.error("Replay run %s inference failed: %s", simulation_run_id, exc, exc_info=True)
        except SQLAlchemyError:
            LOGGER.exception("Database operation failed while processing replay run %s.", simulation_run_id)
            raise

    def _acquire_worker_lock(self):
        connection = self.engine.connect()
        try:
            connection.execute(
                text("SELECT set_config('application_name', :application_name, false)"),
                {"application_name": WORKER_APPLICATION_NAME},
            ).scalar_one()
            acquired = connection.execute(
                text("SELECT pg_try_advisory_lock(:lock_id)"),
                {"lock_id": WORKER_LOCK_ID},
            ).scalar_one()
            connection.commit()
        except SQLAlchemyError:
            connection.close()
            raise
        if not acquired:
            connection.close()
            raise RuntimeError("Another replay worker already holds the PostgreSQL advisory lock.")
        return connection

    def _next_running_run_id(self) -> int | None:
        with Session(self.engine) as session:
            return session.scalar(
                select(SimulationRun.id)
                .where(SimulationRun.state == "running")
                .order_by(SimulationRun.id)
                .limit(1)
            )

    def _load_run_data(
        self,
        simulation_run_id: int,
    ) -> tuple[RunSnapshot | None, dict[int, pd.Series], int]:
        readings_by_building: dict[int, pd.Series] = {}
        with Session(self.engine) as session:
            run = session.scalar(
                select(SimulationRun).where(SimulationRun.id == simulation_run_id)
            )
            if run is None:
                raise ReplayRunError("simulation_not_found", f"Simulation {simulation_run_id} no longer exists.")
            if run.state != "running":
                return None, {}, 0
            if run.speed not in SUPPORTED_SPEEDS:
                raise ReplayRunError("invalid_speed", f"Unsupported replay speed: {run.speed}.")

            building_ids = list(session.scalars(
                select(SimulationRunBuilding.building_id)
                .where(SimulationRunBuilding.simulation_run_id == simulation_run_id)
                .order_by(SimulationRunBuilding.building_id)
            ))
            if not building_ids:
                raise ReplayRunError("no_buildings", "The simulation has no selected buildings.")

            cursor = run.last_processed_ts
            history_anchor = cursor or run.period_start
            history_start = history_anchor - timedelta(hours=FEATURE_HISTORY_HOURS)
            remaining_count = 0
            for building_id in building_ids:
                rows = session.execute(
                    select(HourlyReading.ts, HourlyReading.meter_reading)
                    .where(
                        HourlyReading.run_id == run.source_run_id,
                        HourlyReading.building_id == building_id,
                        HourlyReading.ts >= history_start,
                        HourlyReading.ts <= run.period_end,
                    )
                    .order_by(HourlyReading.ts)
                ).all()
                timestamps = [row.ts for row in rows]
                values = [row.meter_reading for row in rows]
                readings_by_building[building_id] = pd.Series(
                    values,
                    index=pd.DatetimeIndex(timestamps, name="timestamp"),
                    dtype="float64",
                    name="meter_reading",
                )
                remaining_count += sum(
                    run.period_start <= timestamp <= run.period_end
                    and (cursor is None or timestamp > cursor)
                    for timestamp in timestamps
                )

            snapshot = RunSnapshot(
                simulation_run_id=run.id,
                source_run_id=run.source_run_id,
                period_start=run.period_start,
                period_end=run.period_end,
                speed=run.speed,
                last_processed_ts=cursor,
                processed_measurements=run.processed_measurements,
                total_measurements=run.total_measurements,
                model_sha256=run.model_sha256,
                feature_names=tuple(run.feature_names) if run.feature_names is not None else None,
            )

        if snapshot.processed_measurements + remaining_count != snapshot.total_measurements:
            raise ReplayRunError(
                "source_readings_changed",
                "The replay source measurements changed after the simulation was created.",
            )
        return snapshot, readings_by_building, remaining_count

    def _verify_model_version(self, snapshot: RunSnapshot) -> None:
        if snapshot.model_sha256 is not None and snapshot.model_sha256 != self.model.model_sha256:
            raise ReplayRunError(
                "model_version_changed",
                "The model artifact changed after this simulation started; refusing mixed-model results.",
            )
        if snapshot.feature_names is not None and snapshot.feature_names != self.model.feature_names:
            raise ReplayRunError(
                "feature_contract_changed",
                "The ordered model features changed after this simulation started.",
            )

    def _process_timeline(self, snapshot: RunSnapshot, prepared: pd.DataFrame) -> None:
        timeline_start = snapshot.period_start
        if snapshot.last_processed_ts is not None:
            timeline_start = max(timeline_start, snapshot.last_processed_ts + timedelta(hours=1))
        if timeline_start > snapshot.period_end:
            self._complete_run(snapshot.simulation_run_id, snapshot.period_end, 0)
            return

        timeline = pd.date_range(timeline_start, snapshot.period_end, freq="h")
        for offset in range(0, len(timeline), snapshot.speed):
            batch_start = self.clock()
            batch_times = timeline[offset:offset + snapshot.speed]
            scores: list[SimulationScore] = []
            skips: list[SimulationSkip] = []
            processed = 0
            anomaly_count = 0

            for timestamp in batch_times:
                try:
                    timestamp_rows = prepared.xs(timestamp, level="timestamp")
                except KeyError:
                    continue

                valid_mask = timestamp_rows["feature_valid"].to_numpy(dtype=bool)
                valid_rows = timestamp_rows.loc[valid_mask, list(MODEL_FEATURES)]
                if not valid_rows.empty:
                    probabilities = self.model.positive_probabilities(valid_rows)
                    for building_id, probability in zip(valid_rows.index, probabilities, strict=True):
                        score = float(probability)
                        scores.append(SimulationScore(
                            simulation_run_id=snapshot.simulation_run_id,
                            building_id=int(building_id),
                            ts=timestamp.to_pydatetime(),
                            score=score,
                        ))
                        anomaly_count += score >= self.model.threshold

                for building_id, invalid_features in timestamp_rows.loc[
                    ~valid_mask, "invalid_features"
                ].items():
                    if not invalid_features:
                        raise ReplayRunError(
                            "invalid_feature_reason_missing",
                            f"Invalid features were not identified for building {building_id} at {timestamp}.",
                        )
                    skips.append(SimulationSkip(
                        simulation_run_id=snapshot.simulation_run_id,
                        building_id=int(building_id),
                        ts=timestamp.to_pydatetime(),
                        invalid_features=list(invalid_features),
                    ))
                processed += len(timestamp_rows)

            last_timestamp = batch_times[-1].to_pydatetime()
            completed = not self._commit_batch(
                snapshot,
                last_timestamp,
                processed,
                scores,
                skips,
                anomaly_count,
            )
            if completed:
                return

            elapsed = self.clock() - batch_start
            remaining_seconds = 1.0 - elapsed
            if remaining_seconds > 0:
                self.sleep(remaining_seconds)

    def _commit_batch(
        self,
        snapshot: RunSnapshot,
        last_timestamp: datetime,
        processed: int,
        scores: list[SimulationScore],
        skips: list[SimulationSkip],
        anomaly_count: int,
    ) -> bool:
        with Session(self.engine, expire_on_commit=False) as session:
            run = session.scalar(
                select(SimulationRun)
                .where(SimulationRun.id == snapshot.simulation_run_id)
                .with_for_update()
            )
            if run is None or run.state != "running":
                return False
            self._verify_model_version(snapshot)

            new_processed = run.processed_measurements + processed
            if new_processed > run.total_measurements:
                raise ReplayRunError(
                    "measurement_count_exceeded",
                    "The replay attempted to process more measurements than its source count.",
                )
            if scores:
                session.add_all(scores)
            if skips:
                session.add_all(skips)
            run.processed_measurements = new_processed
            run.scored_measurements += len(scores)
            run.skipped_measurements += len(skips)
            run.anomaly_count += anomaly_count
            run.last_processed_ts = last_timestamp
            run.model = self.model.name
            run.model_sha256 = self.model.model_sha256
            run.preprocessing_version = FEATURE_PREPROCESSING_VERSION
            run.feature_names = list(self.model.feature_names)

            if last_timestamp >= run.period_end:
                if new_processed != run.total_measurements:
                    raise ReplayRunError(
                        "measurement_count_mismatch",
                        "Replay reached period_end before all source measurements were processed.",
                    )
                try:
                    persist_simulation_aggregates(
                        session,
                        run,
                        threshold=self.model.threshold,
                    )
                except SimulationAggregationError as exc:
                    raise ReplayRunError("aggregation_failed", str(exc)) from exc
                run.state = "completed"
                run.finished_at = datetime.now(timezone.utc)
            session.commit()
            completed = run.state == "completed"

        if skips:
            LOGGER.warning(
                "Replay run %s skipped %s invalid predictions through %s.",
                snapshot.simulation_run_id,
                len(skips),
                last_timestamp,
            )
        return not completed

    def _complete_run(self, simulation_run_id: int, last_timestamp: datetime, processed: int) -> None:
        with Session(self.engine, expire_on_commit=False) as session:
            run = session.scalar(
                select(SimulationRun)
                .where(SimulationRun.id == simulation_run_id)
                .with_for_update()
            )
            if run is None or run.state != "running":
                return
            if run.processed_measurements + processed != run.total_measurements:
                raise ReplayRunError(
                    "measurement_count_mismatch",
                    "Replay cannot complete because its processed count differs from the source count.",
                )
            run.last_processed_ts = last_timestamp
            run.state = "completed"
            run.finished_at = datetime.now(timezone.utc)
            run.model = self.model.name
            run.model_sha256 = self.model.model_sha256
            run.preprocessing_version = FEATURE_PREPROCESSING_VERSION
            run.feature_names = list(self.model.feature_names)
            session.commit()

    def _mark_failed(self, simulation_run_id: int, error_code: str, error_message: str) -> None:
        with Session(self.engine, expire_on_commit=False) as session:
            run = session.scalar(
                select(SimulationRun)
                .where(SimulationRun.id == simulation_run_id)
                .with_for_update()
            )
            if run is None or run.state != "running":
                return
            run.state = "failed"
            run.finished_at = datetime.now(timezone.utc)
            run.error_code = error_code
            run.error_message = error_message
            session.commit()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    model = load_simulation_model()
    ReplayWorker(get_engine(), model).run_forever()


if __name__ == "__main__":
    main()
