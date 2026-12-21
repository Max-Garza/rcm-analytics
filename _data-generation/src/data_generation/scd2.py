"""Generic SCD2 (Type 2 slowly changing dimension) versioning mechanics.

This module knows nothing about what a patient, provider, or facility
actually is - it only knows how to turn "one or more versions per entity"
into correctly-stamped effective_date/end_date/is_current_flag rows. Every
dimension generator in generators/core.py calls stamp_scd2_versions with
change_events=None today, which produces exactly one version per entity
(the 2026-11-01 scope decision: real multi-version history is deferred).

Adding real history later means writing a new, dimension-specific function
that builds a change_events mapping and passing it into the *same* call
below - this module's logic does not change, and nothing outside
generators/core.py needs to change either. In particular,
generators/patient_access.py (and every other domain's generator) never
references a surrogate key or a version - it only ever references a
dimension by its natural key (patient_id, facility_id, ...), and leaves
resolving "which version was current at this timestamp" to an as-of
join downstream. That's what makes this safe to extend in isolation.
"""

from datetime import datetime

import pandas as pd

ChangeEvents = dict[str, list[tuple[datetime, dict[str, object]]]]


def stamp_scd2_versions(
    entity_df: pd.DataFrame,
    entity_id_col: str,
    window_start: datetime,
    change_events: ChangeEvents | None = None,
) -> pd.DataFrame:
    """Stamp effective_date/end_date/is_current_flag onto entity rows.

    Args:
        entity_df: One row per entity, holding its attribute values. Must
            not already have effective_date/end_date/is_current_flag
            columns.
        entity_id_col: The column in entity_df holding the natural key.
        window_start: The effective_date given to each entity's first
            version.
        change_events: Optional. A mapping of entity_id -> an
            already-time-ordered list of (change_timestamp,
            {changed_column: new_value}) tuples. When None (today's
            default for every dimension), every entity gets exactly one
            version. When provided, each entity gets one row per event
            plus its original version, with end_date closed out to match
            the next version's effective_date, and is_current_flag TRUE
            only on the last row per entity.

    Returns:
        A dataframe with one row per entity version, including
        effective_date, end_date (nullable), and is_current_flag.
    """
    if change_events is None:
        out = entity_df.copy()
        out["effective_date"] = window_start
        out["end_date"] = pd.NaT
        out["is_current_flag"] = True
        return out

    rows: list[dict[str, object]] = []
    for _, base_row in entity_df.iterrows():
        entity_id = base_row[entity_id_col]
        events = change_events.get(entity_id, [])
        version = base_row.to_dict()
        version["effective_date"] = window_start
        for change_ts, changes in events:
            version["end_date"] = change_ts
            version["is_current_flag"] = False
            rows.append(version.copy())
            version = {**version, **changes, "effective_date": change_ts}
        version["end_date"] = pd.NaT
        version["is_current_flag"] = True
        rows.append(version)

    return pd.DataFrame(rows)
