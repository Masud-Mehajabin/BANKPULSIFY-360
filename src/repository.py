"""Cached repository methods for Oracle and local CSV sources."""

from __future__ import annotations

import calendar
from datetime import date
from pathlib import Path
from typing import Any, Protocol, cast

import oracledb
import pandas as pd
import streamlit as st

from config import CACHE_TTL_SECONDS, PROJECT_ROOT, SCOPES, Settings, get_settings
from src.column_map import COLUMN_MAP, COLUMN_NAMES
from src.db import OracleConnectionError, OracleQueryError, get_connection
from src.tables import DATE_COLUMN, TABLE_NAME

TOP_DEPOSITOR_SRV_TYPES = {"Conventional": "C", "Islamic": "I"}


class SchemaValidationError(RuntimeError):
    """Raised when the selected source is missing expected table columns."""


class DataSource(Protocol):
    """Common date and row operations exposed by each repository source."""

    def list_dates(self) -> list[date]: ...

    def latest_date(self) -> date: ...

    def previous_date(self, value: date) -> date | None: ...

    def month_start_date(self, value: date) -> date | None: ...

    def same_day_last_month(self, value: date) -> date | None: ...

    def year_start_date(self, value: date) -> date | None: ...

    def get_row(self, value: date, scope: str = "All") -> pd.Series: ...

    def get_range(self, start: date, end: date, scope: str = "All") -> pd.DataFrame: ...

    def get_top_depositors(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame: ...

    def get_top_borrowers(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame: ...

    def get_channel_deposits_withdrawals(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame: ...


def _scope_columns(scope: str) -> tuple[str, ...]:
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    if scope == "All":
        return COLUMN_NAMES
    selected = {
        column
        for groups in COLUMN_MAP.values()
        for column in groups.get(scope, {}).values()
    }
    return tuple(column for column in COLUMN_NAMES if column in selected or column == DATE_COLUMN)


def _validate_date_column(frame: pd.DataFrame) -> pd.DataFrame:
    if DATE_COLUMN not in frame.columns:
        raise SchemaValidationError(
            f"{TABLE_NAME} is missing required column: {DATE_COLUMN}"
        )
    frame = frame.copy()
    frame[DATE_COLUMN] = pd.to_datetime(frame[DATE_COLUMN]).dt.normalize()
    if frame[DATE_COLUMN].isna().any():
        raise SchemaValidationError(f"{TABLE_NAME}.{DATE_COLUMN} contains NULL.")
    if frame[DATE_COLUMN].duplicated().any():
        raise SchemaValidationError(
            f"{TABLE_NAME}.{DATE_COLUMN} must contain one row per date."
        )
    return frame


def _validate_columns(
    frame: pd.DataFrame, columns: tuple[str, ...] = COLUMN_NAMES
) -> pd.DataFrame:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise SchemaValidationError(
            f"{TABLE_NAME} is missing expected column(s): " + ", ".join(missing)
        )
    return _validate_date_column(frame.loc[:, list(columns)])


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _load_file(sample_path: str, scope: str = "All") -> pd.DataFrame:
    """Read and validate the sample CSV once per cache TTL."""

    path = Path(sample_path)
    if not path.is_file():
        raise FileNotFoundError(f"Sample data file was not found: {path}")
    try:
        columns = _scope_columns(scope)
        frame = pd.read_csv(path, usecols=list(columns), parse_dates=[DATE_COLUMN])
    except (ValueError, pd.errors.ParserError) as exc:
        raise SchemaValidationError(f"Unable to read sample data: {exc}") from exc
    return _validate_columns(frame, columns)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _load_file_dates(sample_path: str) -> pd.DataFrame:
    path = Path(sample_path)
    if not path.is_file():
        raise FileNotFoundError(f"Sample data file was not found: {path}")
    try:
        frame = pd.read_csv(path, usecols=[DATE_COLUMN], parse_dates=[DATE_COLUMN])
    except (ValueError, pd.errors.ParserError) as exc:
        raise SchemaValidationError(f"Unable to read sample data: {exc}") from exc
    return _validate_date_column(frame)


def _oracle_arguments(settings: Settings | None = None) -> tuple[str, str, str]:
    settings = settings or get_settings()
    values = (settings.oracle_user, settings.oracle_password, settings.oracle_dsn)
    names = ("ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_DSN")
    missing = [name for name, value in zip(names, values) if not value]
    if missing:
        raise OracleConnectionError(
            "Oracle data source requires these .env settings: "
            + ", ".join(missing)
        )
    return values[0] or "", values[1] or "", values[2] or ""


def _oracle_settings(user: str, password: str, dsn: str) -> Settings:
    return get_settings().model_copy(
        update={
            "oracle_user": user,
            "oracle_password": password,
            "oracle_dsn": dsn,
        }
    )


def _query_frame(
    query: str,
    binds: dict[str, object],
    user: str,
    password: str,
    dsn: str,
    columns: tuple[str, ...],
) -> pd.DataFrame:
    try:
        with get_connection(_oracle_settings(user, password, dsn)) as connection:
            cursor: oracledb.Cursor = connection.cursor()
            with cursor:
                cast(Any, cursor).execute(query, binds)
                rows = cast(list[tuple[object, ...]], cast(Any, cursor).fetchall())
                return pd.DataFrame(rows, columns=columns)
    except oracledb.Error as exc:
        raise OracleQueryError(
            "Oracle read failed. Check that the read-only account can query "
            f"{TABLE_NAME}, and that the database is available: {exc}"
        ) from exc


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _validate_oracle_schema(user: str, password: str, dsn: str) -> None:
    """Compare accessible table columns against the complete expected schema."""

    query = """
        SELECT column_name
        FROM all_tab_columns
        WHERE table_name = :table_name
    """
    result = _query_frame(
        query,
        {"table_name": TABLE_NAME},
        user,
        password,
        dsn,
        ("column_name",),
    )
    available = {str(value).lower() for value in result["column_name"]}
    missing = [column for column in COLUMN_NAMES if column not in available]
    if missing:
        raise SchemaValidationError(
            f"Oracle table {TABLE_NAME} is missing expected column(s): "
            + ", ".join(missing)
        )


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _oracle_list_dates(user: str, password: str, dsn: str) -> tuple[date, ...]:
    _validate_oracle_schema(user, password, dsn)
    query = (
        f"SELECT {DATE_COLUMN} FROM {TABLE_NAME} "
        f"ORDER BY {DATE_COLUMN} DESC"
    )
    frame = _query_frame(
        query,
        {},
        user,
        password,
        dsn,
        (DATE_COLUMN,),
    )
    return tuple(pd.Timestamp(value).date() for value in frame[DATE_COLUMN])


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _oracle_get_row(
    transaction_date: date,
    user: str,
    password: str,
    dsn: str,
    scope: str = "All",
) -> pd.DataFrame:
    _validate_oracle_schema(user, password, dsn)
    selected_columns = _scope_columns(scope)
    columns = ", ".join(selected_columns)
    query = (
        f"SELECT {columns} FROM {TABLE_NAME} "
        f"WHERE {DATE_COLUMN} = :transaction_date"
    )
    frame = _query_frame(
        query,
        {"transaction_date": transaction_date},
        user,
        password,
        dsn,
        selected_columns,
    )
    return _validate_columns(frame, selected_columns)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _oracle_get_range(
    start_date: date,
    end_date: date,
    user: str,
    password: str,
    dsn: str,
    scope: str = "All",
) -> pd.DataFrame:
    _validate_oracle_schema(user, password, dsn)
    selected_columns = _scope_columns(scope)
    columns = ", ".join(selected_columns)
    query = (
        f"SELECT {columns} FROM {TABLE_NAME} "
        f"WHERE {DATE_COLUMN} >= :start_date "
        f"AND {DATE_COLUMN} <= :end_date "
        f"ORDER BY {DATE_COLUMN}"
    )
    frame = _query_frame(
        query,
        {"start_date": start_date, "end_date": end_date},
        user,
        password,
        dsn,
        selected_columns,
    )
    return _validate_columns(frame, selected_columns)


def _nearest_on_or_before(dates: list[date], target: date) -> date | None:
    candidates = [value for value in dates if value <= target]
    return candidates[-1] if candidates else None


class FileSource:
    """Repository implementation backed by the supplied sample CSV."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (
            PROJECT_ROOT / "data" / "sample" / "bi_master_data_sample.csv"
        )

    def _frame(self, scope: str = "All") -> pd.DataFrame:
        return _load_file(str(self.path), scope)

    def list_dates(self) -> list[date]:
        """Return all available dates newest first."""

        values = _load_file_dates(str(self.path))[DATE_COLUMN].dt.date.tolist()
        return sorted(values, reverse=True)

    def latest_date(self) -> date:
        """Return the newest date present in the file."""

        dates = self.list_dates()
        if not dates:
            raise ValueError(f"No transaction dates are present in {self.path}.")
        return dates[0]

    def previous_date(self, value: date) -> date | None:
        """Return the nearest reporting date strictly earlier than value."""

        return next((item for item in self.list_dates() if item < value), None)

    def month_start_date(self, value: date) -> date | None:
        """Return first available date this month, or the nearest earlier date."""

        dates = sorted(self.list_dates())
        month_dates = [
            item
            for item in dates
            if item.year == value.year
            and item.month == value.month
            and item < value
        ]
        return month_dates[0] if month_dates else _nearest_on_or_before(
            dates,
            date(value.year, value.month, 1),
        )

    def same_day_last_month(self, value: date) -> date | None:
        """Return nearest available date on or before last month's matching day."""

        year, month = value.year, value.month - 1
        if month == 0:
            year -= 1
            month = 12
        target = date(year, month, min(value.day, calendar.monthrange(year, month)[1]))
        return _nearest_on_or_before(sorted(self.list_dates()), target)

    def year_start_date(self, value: date) -> date | None:
        """Return first available date this year, or the nearest earlier date."""

        dates = sorted(self.list_dates())
        year_dates = [
            item for item in dates if item.year == value.year and item < value
        ]
        return year_dates[0] if year_dates else _nearest_on_or_before(
            dates,
            date(value.year, 1, 1),
        )

    def get_row(self, value: date, scope: str = "All") -> pd.Series:
        """Return the wide transaction row for an exact date."""

        frame = self._frame(scope)
        match = frame.loc[frame[DATE_COLUMN].dt.date.eq(value)]
        if match.empty:
            raise KeyError(f"No {TABLE_NAME} row exists for {value.isoformat()}.")
        return match.iloc[0].copy()

    def get_range(self, start: date, end: date, scope: str = "All") -> pd.DataFrame:
        """Return existing transaction rows in the inclusive date range."""

        if start > end:
            raise ValueError("Range start date must be on or before end date.")
        frame = self._frame(scope)
        mask = frame[DATE_COLUMN].dt.date.between(start, end)
        return frame.loc[mask].copy().reset_index(drop=True)

    def get_top_depositors(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame:
        raise ValueError(
            "Top Depositors requires the Oracle data source; "
            "RSP_TOP_DEPOSITORS is not available for file-backed data."
        )

    def get_top_borrowers(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame:
        raise ValueError(
            "Top Borrowers requires the Oracle data source; "
            "RSP_TOP_CREDITORS is not available for file-backed data."
        )

    def get_channel_deposits_withdrawals(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame:
        raise ValueError(
            "Channel analysis requires the Oracle data source; "
            "cor_trans_client_hist is not available for file-backed data."
        )


class OracleSource:
    """Oracle implementation with schema validation and TTL-cached queries."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.user, self.password, self.dsn = _oracle_arguments(self.settings)

    def validate_schema(self) -> None:
        """Raise an actionable error when an expected table column is missing."""

        _validate_oracle_schema(self.user, self.password, self.dsn)

    def list_dates(self) -> list[date]:
        self.validate_schema()
        return list(_oracle_list_dates(self.user, self.password, self.dsn))

    def latest_date(self) -> date:
        dates = self.list_dates()
        if not dates:
            raise ValueError(f"No transaction dates are present in {TABLE_NAME}.")
        return dates[0]

    def previous_date(self, value: date) -> date | None:
        return next((item for item in self.list_dates() if item < value), None)

    def month_start_date(self, value: date) -> date | None:
        dates = sorted(self.list_dates())
        month_dates = [
            item
            for item in dates
            if item.year == value.year
            and item.month == value.month
            and item < value
        ]
        return month_dates[0] if month_dates else _nearest_on_or_before(
            dates,
            date(value.year, value.month, 1),
        )

    def same_day_last_month(self, value: date) -> date | None:
        year, month = value.year, value.month - 1
        if month == 0:
            year -= 1
            month = 12
        target = date(year, month, min(value.day, calendar.monthrange(year, month)[1]))
        return _nearest_on_or_before(sorted(self.list_dates()), target)

    def year_start_date(self, value: date) -> date | None:
        dates = sorted(self.list_dates())
        year_dates = [
            item for item in dates if item.year == value.year and item < value
        ]
        return year_dates[0] if year_dates else _nearest_on_or_before(
            dates,
            date(value.year, 1, 1),
        )

    def get_row(self, value: date, scope: str = "All") -> pd.Series:
        frame = _oracle_get_row(value, self.user, self.password, self.dsn, scope)
        if frame.empty:
            raise KeyError(f"No {TABLE_NAME} row exists for {value.isoformat()}.")
        return frame.iloc[0].copy()

    def get_range(self, start: date, end: date, scope: str = "All") -> pd.DataFrame:
        if start > end:
            raise ValueError("Range start date must be on or before end date.")
        return _oracle_get_range(start, end, self.user, self.password, self.dsn, scope)

    def get_top_depositors(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame:
        """Execute RSP_TOP_DEPOSITORS for the scope's service type(s)."""

        return self._call_top_procedure(
            "RSP_TOP_DEPOSITORS", "Top Depositors", transaction_date, scope
        )

    def get_top_borrowers(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame:
        """Execute RSP_TOP_CREDITORS for the scope's service type(s), all branches."""

        return self._call_top_procedure(
            "RSP_TOP_CREDITORS",
            "Top Borrowers",
            transaction_date,
            scope,
            {"PBRANCH_ID": None},
        )

    def _call_top_procedure(
        self,
        procedure: str,
        label: str,
        transaction_date: date,
        scope: str,
        extra_arguments: dict[str, Any] | None = None,
    ) -> pd.DataFrame:
        """Run a ranking procedure once per service type and combine the rows.

        Scope "All" runs the procedure with 'C' then 'I'; a specific scope runs it
        once. Each row carries BR_SRV_TYPE. `procedure` is a fixed constant.
        """

        if scope not in SCOPES:
            raise ValueError(f"Unsupported scope: {scope!r}")
        service_types = ("C", "I") if scope == "All" else (TOP_DEPOSITOR_SRV_TYPES[scope],)
        extra = extra_arguments or {}
        extra_call = "".join(f"{name} => :{name},\n" for name in extra)

        try:
            with get_connection(self.settings) as connection:
                connection.call_timeout = max(connection.call_timeout, 120_000)
                frames: list[pd.DataFrame] = []
                for service_type in service_types:
                    with connection.cursor() as cursor:
                        out_cursor = cast(Any, cursor).var(cast(Any, oracledb).CURSOR)
                        cast(Any, cursor).execute(
                            f"""
                            BEGIN
                                {procedure}(
                                    {extra_call}PTRANS_DATE => :PTRANS_DATE,
                                    PTOP_NO => :PTOP_NO,
                                    PBR_SRV_TYPE => :PBR_SRV_TYPE,
                                    PRESULT_SET_CUR => :PRESULT_SET_CUR
                                );
                            END;
                            """,
                            {
                                **extra,
                                "PTRANS_DATE": transaction_date.strftime("%d/%m/%Y"),
                                "PTOP_NO": "40",
                                "PBR_SRV_TYPE": service_type,
                                "PRESULT_SET_CUR": out_cursor,
                            },
                        )
                        ref_cursor = out_cursor.getvalue()
                        if ref_cursor is None or ref_cursor.description is None:
                            continue
                        try:
                            columns = tuple(
                                str(metadata[0]) for metadata in ref_cursor.description
                            )
                            frame = pd.DataFrame(ref_cursor.fetchall(), columns=columns)
                        finally:
                            ref_cursor.close()
                        frame["BR_SRV_TYPE"] = service_type
                        frames.append(frame)
                if not frames:
                    return pd.DataFrame()
                return pd.concat(frames, ignore_index=True)
        except oracledb.Error as exc:
            if "4024" in str(exc).upper() or "TIMEOUT" in str(exc).upper():
                raise OracleQueryError(
                    f"The {procedure} procedure exceeded the dashboard "
                    "120-second database call limit. The procedure should also "
                    "be checked in the database because this is a network or "
                    f"database-execution timeout, not a local 1-second timer: {exc}"
                ) from exc
            raise OracleQueryError(
                f"Unable to retrieve {label} from Oracle. "
                f"Check that {procedure} is available and the read-only "
                f"account can execute it: {exc}"
            ) from exc

    def get_channel_deposits_withdrawals(
        self, transaction_date: date, scope: str = "All"
    ) -> pd.DataFrame:
        """Query channel-wise deposit and withdrawal totals for one date and scope."""

        if scope not in SCOPES:
            raise ValueError(f"Unsupported scope: {scope!r}")
        srv_type = {"Conventional": "C", "Islamic": "I"}.get(scope)
        scope_filter = (
            "AND mis_lib.fxn_get_br_srv_type(c.branch_id) = :srv_type"
            if srv_type
            else ""
        )
        query = f"""
            WITH trans_channel AS
            (
                SELECT
                    CASE
                        WHEN c.trans_mode = 'C'
                            THEN 'Cash'
                        WHEN c.trans_mode = 'T'
                             AND c.make_by IN ('ATM','POS')
                            THEN 'ATM'
                        WHEN c.trans_mode = 'T'
                             AND c.make_by IN ('imdlware','corp_ib_rtgs','crp_imdlware')
                            THEN 'iBanking'
                        WHEN c.trans_mode IN ('T','L')
                             AND c.make_by NOT IN
                             ('ATM','POS','imdlware','corp_ib_rtgs',
                              'crp_imdlware','system1')
                            THEN 'Branch'
                    END Channel,
                    c.dr_cr,
                    c.amount_ccy
                FROM cor_trans_client_hist c
                WHERE c.trans_dt = :variable
                  AND mis_lib.fxn_get_rev_flag_client(
                        c.branch_id,
                        c.trans_dt,
                        c.batch_no,
                        c.tracer_no
                      ) = 0
                  {scope_filter}
                  AND c.function_id <> '0201091'
                  AND c.make_by <> 'system1'
            )
            SELECT
                t.Channel,
                SUM(
                    CASE
                        WHEN t.dr_cr = 'C' THEN t.amount_ccy
                        ELSE 0
                    END
                ) Deposited_Amount,
                SUM(
                    CASE
                        WHEN t.dr_cr = 'D' THEN t.amount_ccy
                        ELSE 0
                    END
                ) Withdrawal_Amount
            FROM trans_channel t
            GROUP BY t.Channel
        """
        try:
            with get_connection(self.settings) as connection:
                connection.call_timeout = max(connection.call_timeout, 120_000)
                with connection.cursor() as cursor:
                    parameters: dict[str, object] = {"variable": transaction_date}
                    if srv_type:
                        parameters["srv_type"] = srv_type
                    cast(Any, cursor).execute(query, parameters)
                    columns = (
                        "Channel",
                        "Deposited_Amount",
                        "Withdrawal_Amount",
                    )
                    rows: list[tuple[object, object, object]] = cast(
                        Any, cursor
                    ).fetchall()
                    return pd.DataFrame(rows, columns=columns)
        except oracledb.Error as exc:
            raise OracleQueryError(
                "Unable to retrieve Deposit & Withdrawal Analysis from Oracle. "
                f"Check database availability and query permissions: {exc}"
            ) from exc


def get_source() -> DataSource:
    """Build the repository configured by DATA_SOURCE."""

    source = get_settings().data_source
    if source == "file":
        return FileSource()
    if source == "oracle":
        return OracleSource()
    raise ValueError(f"Unsupported DATA_SOURCE setting: {source}")


def list_dates() -> list[date]:
    """Return all source dates, newest first."""

    return get_source().list_dates()


def latest_date() -> date:
    """Return the latest date present in the selected source."""

    return get_source().latest_date()


def previous_date(value: date) -> date | None:
    """Find the nearest available date strictly before value."""

    return get_source().previous_date(value)


def month_start_date(value: date) -> date | None:
    """Find the first available date in value's month, with an earlier fallback."""

    return get_source().month_start_date(value)


def same_day_last_month(value: date) -> date | None:
    """Find the nearest available date on or before the matching prior-month day."""

    return get_source().same_day_last_month(value)


def year_start_date(value: date) -> date | None:
    """Find the first available date in value's year, with an earlier fallback."""

    return get_source().year_start_date(value)


def get_row(value: date, scope: str = "All") -> pd.Series:
    """Return one wide row for the requested transaction date."""

    return get_source().get_row(value, scope)


def get_range(start: date, end: date, scope: str = "All") -> pd.DataFrame:
    """Return existing wide rows in the inclusive date range."""

    return get_source().get_range(start, end, scope)


def get_top_depositors(transaction_date: date, scope: str = "All") -> pd.DataFrame:
    """Return live top depositor rows (Islamic first) for a date and scope."""

    return get_source().get_top_depositors(transaction_date, scope)


def get_top_borrowers(transaction_date: date, scope: str = "All") -> pd.DataFrame:
    """Return live top borrower rows for a date and scope."""

    return get_source().get_top_borrowers(transaction_date, scope)


def get_channel_deposits_withdrawals(
    transaction_date: date, scope: str = "All"
) -> pd.DataFrame:
    """Return live channel-wise deposited and withdrawn totals for a scope."""

    return get_source().get_channel_deposits_withdrawals(transaction_date, scope)


def get_data(scope: str = "All") -> pd.DataFrame:
    """Return the dataset for legacy data-quality and chart workflows."""

    source = get_source()
    dates = source.list_dates()
    if not dates:
        return pd.DataFrame(columns=_scope_columns(scope))
    return source.get_range(min(dates), max(dates), scope)


def get_available_dates() -> list[pd.Timestamp]:
    """Compatibility alias returning dates as normalized pandas timestamps."""

    return [pd.Timestamp(value) for value in list_dates()]


def refresh_data() -> None:
    """Clear cached file and Oracle query results."""

    _load_file.clear()
    _load_file_dates.clear()
    _validate_oracle_schema.clear()
    _oracle_list_dates.clear()
    _oracle_get_row.clear()
    _oracle_get_range.clear()
