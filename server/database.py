import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from server.state_detection import detect_state


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "behavior.db"
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
FEATURE_COLUMNS = (
    "typing_speed",
    "error_rate",
    "iki_mean",
    "iki_var",
    "pause_ratio",
    "mouse_mean",
    "mouse_var",
    "click_rate",
)
OFFLINE_STATE = "Offline"
OFFLINE_TIMEOUT_SECONDS = int(os.getenv("SDS_OFFLINE_TIMEOUT_SECONDS", "90"))


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with get_connection() as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS hourly_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                computer_id TEXT NOT NULL,
                hour_bucket TEXT NOT NULL,
                sample_count INTEGER NOT NULL,
                focus_count INTEGER NOT NULL,
                stress_count INTEGER NOT NULL,
                fatigue_count INTEGER NOT NULL,
                dominant_state TEXT NOT NULL,
                last_updated TEXT NOT NULL,
                typing_speed REAL NOT NULL,
                error_rate REAL NOT NULL,
                iki_mean REAL NOT NULL,
                iki_var REAL NOT NULL,
                pause_ratio REAL NOT NULL,
                mouse_mean REAL NOT NULL,
                mouse_var REAL NOT NULL,
                click_rate REAL NOT NULL,
                UNIQUE(computer_id, hour_bucket)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                computer_id TEXT NOT NULL,
                hour_bucket TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                UNIQUE(computer_id, hour_bucket, alert_type)
            )
            """
        )
    _migrate_legacy_metrics()


def _now():
    return datetime.now()


def _format_timestamp(value):
    return value.strftime(TIMESTAMP_FORMAT)


def _hour_bucket(value):
    return _format_timestamp(value.replace(minute=0, second=0, microsecond=0))


def _parse_timestamp(value):
    return datetime.strptime(value, TIMESTAMP_FORMAT)


def _is_system_offline(last_updated, now=None):
    now = now or _now()
    return (now - _parse_timestamp(last_updated)) > timedelta(seconds=OFFLINE_TIMEOUT_SECONDS)


def _display_state(last_updated, dominant_state, now=None):
    if _is_system_offline(last_updated, now=now):
        return OFFLINE_STATE
    return dominant_state


def _weighted_average(current_value, current_count, new_value):
    return ((current_value * current_count) + new_value) / (current_count + 1)


def _dominant_state(counts):
    return max(counts, key=counts.get)


def _migrate_legacy_metrics():
    with get_connection() as connection:
        cursor = connection.cursor()
        hourly_count = cursor.execute("SELECT COUNT(*) FROM hourly_metrics").fetchone()[0]
        legacy_table = cursor.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = 'metrics'
            """
        ).fetchone()

        if hourly_count > 0 or legacy_table is None:
            return

        legacy_rows = cursor.execute(
            """
            SELECT
                computer_id,
                timestamp,
                typing_speed,
                error_rate,
                iki_mean,
                iki_var,
                pause_ratio,
                mouse_mean,
                mouse_var,
                click_rate
            FROM metrics
            ORDER BY timestamp ASC
            """
        ).fetchall()

    for row in legacy_rows:
        store_sample(
            row["computer_id"],
            {
                "typing_speed": row["typing_speed"],
                "error_rate": row["error_rate"],
                "iki_mean": row["iki_mean"],
                "iki_var": row["iki_var"],
                "pause_ratio": row["pause_ratio"],
                "mouse_mean": row["mouse_mean"],
                "mouse_var": row["mouse_var"],
                "click_rate": row["click_rate"],
            },
            recorded_at=_parse_timestamp(row["timestamp"]),
        )


def store_sample(computer_id, features, recorded_at=None):
    recorded_at = recorded_at or _now()
    last_updated = _format_timestamp(recorded_at)
    hour_bucket = _hour_bucket(recorded_at)
    detected_state = detect_state(features)

    with get_connection() as connection:
        cursor = connection.cursor()
        row = cursor.execute(
            "SELECT * FROM hourly_metrics WHERE computer_id = ? AND hour_bucket = ?",
            (computer_id, hour_bucket),
        ).fetchone()

        if row is None:
            counts = {"Focus": 0, "Stress": 0, "Fatigue": 0}
            counts[detected_state] = 1
            cursor.execute(
                """
                INSERT INTO hourly_metrics (
                    computer_id, hour_bucket, sample_count,
                    focus_count, stress_count, fatigue_count,
                    dominant_state, last_updated,
                    typing_speed, error_rate, iki_mean, iki_var,
                    pause_ratio, mouse_mean, mouse_var, click_rate
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    computer_id,
                    hour_bucket,
                    1,
                    counts["Focus"],
                    counts["Stress"],
                    counts["Fatigue"],
                    detected_state,
                    last_updated,
                    float(features["typing_speed"]),
                    float(features["error_rate"]),
                    float(features["iki_mean"]),
                    float(features["iki_var"]),
                    float(features["pause_ratio"]),
                    float(features["mouse_mean"]),
                    float(features["mouse_var"]),
                    float(features["click_rate"]),
                ),
            )
            return {
                "computer_id": computer_id,
                "hour_bucket": hour_bucket,
                "dominant_state": detected_state,
                "last_updated": last_updated,
            }

        updated_values = {}
        current_count = row["sample_count"]

        for feature_name in FEATURE_COLUMNS:
            updated_values[feature_name] = _weighted_average(
                row[feature_name],
                current_count,
                float(features[feature_name]),
            )

        counts = {
            "Focus": row["focus_count"],
            "Stress": row["stress_count"],
            "Fatigue": row["fatigue_count"],
        }
        counts[detected_state] += 1
        dominant_state = _dominant_state(counts)

        cursor.execute(
            """
            UPDATE hourly_metrics
            SET sample_count = ?,
                focus_count = ?,
                stress_count = ?,
                fatigue_count = ?,
                dominant_state = ?,
                last_updated = ?,
                typing_speed = ?,
                error_rate = ?,
                iki_mean = ?,
                iki_var = ?,
                pause_ratio = ?,
                mouse_mean = ?,
                mouse_var = ?,
                click_rate = ?
            WHERE id = ?
            """,
            (
                current_count + 1,
                counts["Focus"],
                counts["Stress"],
                counts["Fatigue"],
                dominant_state,
                last_updated,
                updated_values["typing_speed"],
                updated_values["error_rate"],
                updated_values["iki_mean"],
                updated_values["iki_var"],
                updated_values["pause_ratio"],
                updated_values["mouse_mean"],
                updated_values["mouse_var"],
                updated_values["click_rate"],
                row["id"],
            ),
        )

        return {
            "computer_id": computer_id,
            "hour_bucket": hour_bucket,
            "dominant_state": dominant_state,
            "last_updated": last_updated,
        }


def get_recent_states(computer_id, limit=5):
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT hour_bucket, dominant_state
            FROM hourly_metrics
            WHERE computer_id = ?
            ORDER BY hour_bucket DESC
            LIMIT ?
            """,
            (computer_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def has_alert_for_hour(computer_id, hour_bucket, alert_type):
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT 1
            FROM alerts
            WHERE computer_id = ? AND hour_bucket = ? AND alert_type = ?
            """,
            (computer_id, hour_bucket, alert_type),
        ).fetchone()
    return row is not None


def record_alert(computer_id, hour_bucket, alert_type):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR IGNORE INTO alerts (computer_id, hour_bucket, alert_type, sent_at)
            VALUES (?, ?, ?, ?)
            """,
            (computer_id, hour_bucket, alert_type, _format_timestamp(_now())),
        )


def _calculate_productivity(rows):
    focus_total = sum(row["focus_count"] for row in rows)
    stress_total = sum(row["stress_count"] for row in rows)
    denominator = focus_total + stress_total
    if denominator == 0:
        return 0
    return round((focus_total / denominator) * 100, 1)


def get_system_summaries():
    now = _now()
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM hourly_metrics
            ORDER BY computer_id ASC, hour_bucket DESC
            """
        ).fetchall()

    grouped_rows = {}
    for row in rows:
        grouped_rows.setdefault(row["computer_id"], []).append(row)

    systems = []
    for computer_id, computer_rows in grouped_rows.items():
        latest = computer_rows[0]
        state = _display_state(latest["last_updated"], latest["dominant_state"], now=now)
        systems.append(
            {
                "computer_id": computer_id,
                "state": state,
                "last_updated": latest["last_updated"],
                "productivity_score": 0 if state == OFFLINE_STATE else _calculate_productivity(computer_rows),
                "sample_count": latest["sample_count"],
            }
        )

    return systems


def get_computer_detail(computer_id, hour_limit=72):
    now = _now()
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM hourly_metrics
            WHERE computer_id = ?
            ORDER BY hour_bucket DESC
            LIMIT ?
            """,
            (computer_id, hour_limit),
        ).fetchall()

    if not rows:
        return None

    latest = rows[0]
    ordered_rows = list(reversed(rows))
    current_state = _display_state(latest["last_updated"], latest["dominant_state"], now=now)

    return {
        "computer_id": computer_id,
        "current_state": current_state,
        "last_updated": latest["last_updated"],
        "productivity_score": 0 if current_state == OFFLINE_STATE else _calculate_productivity(rows),
        "heatmap_hours": [
            {
                "hour_bucket": row["hour_bucket"],
                "state": row["dominant_state"],
            }
            for row in ordered_rows
        ],
        "logs": [
            {
                "hour_bucket": row["hour_bucket"],
                "state": row["dominant_state"],
                "sample_count": row["sample_count"],
                "focus_count": row["focus_count"],
                "stress_count": row["stress_count"],
                "fatigue_count": row["fatigue_count"],
            }
            for row in rows
        ],
    }


def get_analytics_snapshot():
    with get_connection() as connection:
        state_rows = connection.execute(
            """
            SELECT dominant_state, COUNT(*) AS total
            FROM hourly_metrics
            GROUP BY dominant_state
            """
        ).fetchall()

        timeline_rows = connection.execute(
            """
            SELECT
                hour_bucket,
                SUM(CASE WHEN dominant_state = 'Focus' THEN 1 ELSE 0 END) AS focus_total,
                SUM(CASE WHEN dominant_state = 'Stress' THEN 1 ELSE 0 END) AS stress_total,
                SUM(CASE WHEN dominant_state = 'Fatigue' THEN 1 ELSE 0 END) AS fatigue_total
            FROM hourly_metrics
            GROUP BY hour_bucket
            ORDER BY hour_bucket DESC
            LIMIT 24
            """
        ).fetchall()

    state_counts = {"Focus": 0, "Stress": 0, "Fatigue": 0}
    for row in state_rows:
        state_counts[row["dominant_state"]] = row["total"]

    ordered_timeline = list(reversed(timeline_rows))

    return {
        "state_counts": state_counts,
        "timeline": [
            {
                "hour_bucket": row["hour_bucket"],
                "focus_total": row["focus_total"],
                "stress_total": row["stress_total"],
                "fatigue_total": row["fatigue_total"],
            }
            for row in ordered_timeline
        ],
        "systems": get_system_summaries(),
    }
