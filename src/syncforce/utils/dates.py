import calendar
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal, overload

import polars as pl

from .logging import get_logger

# =========================

# Exceptions

# =========================


class DateExtractionError(Exception):
    """Raised when date cannot be extracted from filename."""

    def __init__(self, message: str, filename: str | None = None, patterns_tried: int = 0) -> None:

        super().__init__(message)

        self.filename = filename

        self.patterns_tried = patterns_tried


# =========================
# Types / return conventions
# =========================
DateReturn = Literal["date", "datetime", "polars_date", "polars_datetime"]
DateLike = date | datetime
AnyDateReturn = date | datetime | object  # object covers Polars scalar values


def _to_return(dt: datetime, default: DateReturn) -> AnyDateReturn:
    """
    Convert a python datetime into the requested return type.

    - "date" -> datetime.date
    - "datetime" -> datetime.datetime
    - "polars_date" -> Polars Date scalar value
    - "polars_datetime" -> Polars Datetime scalar value
    """

    if default == "datetime":
        return dt

    if default == "date":
        return dt.date()

    # Polars scalars: create a 1-element literal expression, cast, then extract its value.

    if default == "polars_datetime":
        return pl.lit(dt).cast(pl.Datetime).to_series().item()

    if default == "polars_date":
        return pl.lit(dt.date()).cast(pl.Date).to_series().item()

    raise ValueError(f"Unknown default={default!r}; expected one of: date, datetime, polars_date, polars_datetime")


def extract_date_from_filename(filename: str, default: DateReturn = "date") -> AnyDateReturn:
    """

    Extract a month+year from a filename like "Fee Summary Report March 2025"

    and return the last day of that month.



    Args:

        filename: Input filename text

        default: "date" | "datetime" | "polars_date" | "polars_datetime"



    Returns:

        End-of-month as:

          - datetime.date (default="date")

          - datetime.datetime at midnight (default="datetime")

          - Polars Date scalar value (default="polars_date")

          - Polars Datetime scalar value (default="polars_datetime")



    Raises:

        ValueError: if extraction fails

    """

    pattern = (
        r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
        r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{4})"
    )

    match = re.search(pattern, filename, flags=re.IGNORECASE)

    if not match:
        raise ValueError(f"Filename '{filename}' does not match expected date pattern")

    month_name, year_str = match.groups()

    try:
        # calendar.month_name: ["", "January", ...]

        month_num = list(calendar.month_name).index(month_name.capitalize())

        year_num = int(year_str)

    except Exception as e:
        raise ValueError(f"Error parsing month/year from filename '{filename}'") from e

    last_day = calendar.monthrange(year_num, month_num)[1]

    return _to_return(datetime(year_num, month_num, last_day), default)


def quarter_to_datetime(quarter_str: str, default: DateReturn = "datetime") -> AnyDateReturn:
    """
    Convert quarter string (e.g., "Q3 2025") to end-of-quarter.


    Args:

        quarter_str: "Q{1-4} YYYY"

        default: "date" | "datetime" | "polars_date" | "polars_datetime"



    Returns:

        End-of-quarter as per `default`.

    """

    quarter, year = quarter_str.split()

    q = int(quarter[1])

    y = int(year)

    end_month = q * 3

    last_day = calendar.monthrange(y, end_month)[1]

    return _to_return(datetime(y, end_month, last_day), default)


def get_last_day_of_month(row: pl.Series | tuple[object, object] | list[object]) -> str:
    """

    Calculate last day of month from [year, month] and return YYYY-MM-DD.



    This is kept as a small utility for compatibility with existing code.

    For Polars DataFrames, prefer expression-based logic rather than row-wise UDFs.



    Accepts:

      - pl.Series with at least 2 elements

      - list/tuple-like with at least 2 elements



    Raises:

      ValueError("No data") if year/month is missing/null.

    """

    if isinstance(row, pl.Series):
        if row.len() < 2:
            raise ValueError("No data")

        y, m = row[0], row[1]

        if y is None or m is None:
            raise ValueError("No data")

    else:
        try:
            y, m = row[0], row[1]  # type: ignore[index]

        except Exception as e:
            raise ValueError("No data") from e

        if y is None or m is None:
            raise ValueError("No data")

    year = int(y)
    month = int(m)
    last_day = calendar.monthrange(year, month)[1]
    return f"{year}-{month:02d}-{last_day}"


# =========================
# Pattern engine
# =========================


def _parse_quarter_token(token: str) -> tuple[int, int] | None:
    m = re.search(r"(\d{4})[_\-]?Q([1-4])", token, flags=re.IGNORECASE)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def _parse_year_week_token(token: str) -> tuple[int, int] | None:
    m = re.search(r"(\d{4})[_\-]?W(\d{2})", token, flags=re.IGNORECASE)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def _parse_fiscal_year_token(token: str) -> int | None:
    """
    Parse FY tokens: 'FY2025' or 'FY25' -> 2025 (assumes 2000-based for 2-digit).
    """

    m = re.search(r"FY(\d{2,4})", token, flags=re.IGNORECASE)
    if not m:
        return None
    y = m.group(1)
    return (2000 + int(y)) if len(y) == 2 else int(y)


def _quarter_end_datetime(year: int, quarter: int) -> datetime:
    month = quarter * 3
    # Q1/Q2/Q3/Q4 end days are fixed: Mar 31, Jun 30, Sep 30, Dec 31
    day = [31, 30, 30, 31][quarter - 1]
    return datetime(year, month, day)


def _quarter_start_datetime(year: int, quarter: int) -> datetime:
    month = (quarter - 1) * 3 + 1
    return datetime(year, month, 1)


def _iso_week_monday_datetime(year: int, week: int) -> datetime:
    return datetime.fromisocalendar(year, week, 1)


@dataclass(frozen=True, slots=True)
class DatePattern:
    """A date pattern with regex and strptime format, plus optional transformer."""

    name: str
    regex: str
    date_format: str
    description: str = ""
    transformer: Callable[[str], str] | None = None

    @overload
    def extract(self, text: str, default: Literal["date"]) -> date | None: ...

    @overload
    def extract(self, text: str, default: Literal["datetime"]) -> datetime | None: ...

    @overload
    def extract(self, text: str, default: Literal["polars_date"]) -> object | None: ...

    @overload
    def extract(self, text: str, default: Literal["polars_datetime"]) -> object | None: ...

    def extract(self, text: str, default: DateReturn) -> AnyDateReturn | None:
        """

        Try to extract a date/datetime from `text` using this pattern.



        Returns:

          - datetime.date when default="date"

          - datetime.datetime when default="datetime"

          - Polars scalar value when default="polars_date"/"polars_datetime"

        """

        m = re.search(self.regex, text)

        if not m:
            return None

        token = m.group(0)

        if self.transformer is not None:
            token = self.transformer(token)

        # Custom formats not supported by strptime

        if self.name == "quarter_format":
            parsed = _parse_quarter_token(token)

            if not parsed:
                return None

            y, q = parsed

            return _to_return(_quarter_end_datetime(y, q), default)

        if self.name == "year_week":
            parsed = _parse_year_week_token(token)

            if not parsed:
                return None

            y, w = parsed

            return _to_return(_iso_week_monday_datetime(y, w), default)

        if self.name == "fiscal_year":
            y = _parse_fiscal_year_token(token)

            if y is None:
                return None

            # Default interpretation: fiscal year end on Dec 31

            return _to_return(datetime(y, 12, 31), default)

        # Standard parsing

        try:
            dt = datetime.strptime(token, self.date_format)

        except ValueError:
            return None

        return _to_return(dt, default)


# ============ COMMON DATE PATTERNS ============


COMMON_DATE_PATTERNS: list[DatePattern] = [
    # ISO formats (most common, check first)
    DatePattern(
        name="iso_date",
        regex=r"\d{4}-\d{2}-\d{2}",
        date_format="%Y-%m-%d",
        description="ISO date: 2025-09-30",
    ),
    DatePattern(
        name="iso_date_no_dash",
        regex=r"\d{8}",
        date_format="%Y%m%d",
        description="ISO date without dashes: 20250930",
    ),
    # Year-Month formats
    DatePattern(
        name="year_month_dash",
        regex=r"\d{4}-\d{2}(?!\d)",
        date_format="%Y-%m",
        description="Year-month: 2025-09",
    ),
    DatePattern(
        name="year_month_no_dash",
        regex=r"\d{6}(?!\d)",
        date_format="%Y%m",
        description="Year-month without dash: 202509",
    ),
    # US formats (MM/DD/YYYY, MM-DD-YYYY)
    DatePattern(
        name="us_date_slash",
        regex=r"\d{2}/\d{2}/\d{4}",
        date_format="%m/%d/%Y",
        description="US date with slashes: 09/30/2025",
    ),
    DatePattern(
        name="us_date_dash",
        regex=r"\d{2}-\d{2}-\d{4}",
        date_format="%m-%d-%Y",
        description="US date with dashes: 09-30-2025",
    ),
    # European formats (DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY)
    DatePattern(
        name="eu_date_slash",
        regex=r"\d{2}/\d{2}/\d{4}",
        date_format="%d/%m/%Y",
        description="EU date with slashes: 30/09/2025",
    ),
    DatePattern(
        name="eu_date_dot",
        regex=r"\d{2}\.\d{2}\.\d{4}",
        date_format="%d.%m.%Y",
        description="EU date with dots: 30.09.2025",
    ),
    # Month name formats
    DatePattern(
        name="month_name_long",
        regex=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)[_\-\s]?\d{1,2}[_\-\s,]?\d{4}",
        date_format="%B %d %Y",
        description="Month name: September 30 2025",
        transformer=lambda s: re.sub(r"[_\-,]", " ", s),
    ),
    DatePattern(
        name="month_abbrev",
        regex=r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[_\-\s]?\d{1,2}[_\-\s,]?\d{4}",
        date_format="%b %d %Y",
        description="Month abbreviation: Sep 30 2025",
        transformer=lambda s: re.sub(r"[_\-,]", " ", s),
    ),
    DatePattern(
        name="day_month_name_year",
        regex=r"\d{1,2}[_\-\s]?(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)[_\-\s]?\d{4}",
        date_format="%d %B %Y",
        description="Day month year: 30 September 2025",
        transformer=lambda s: re.sub(r"[_\-,]", " ", s),
    ),
    # Quarter formats
    DatePattern(
        name="quarter_format",
        regex=r"\d{4}[_\-]?Q[1-4]",
        date_format="%Y Q%q",  # Custom handling needed
        description="Quarter: 2025Q3 or 2025-Q3",
    ),
    # Week formats
    DatePattern(
        name="year_week",
        regex=r"\d{4}[_\-]?W\d{2}",
        date_format="%Y W%W",  # Custom handling needed
        description="Year-week: 2025W39 or 2025-W39",
    ),
    # Fiscal year formats
    DatePattern(
        name="fiscal_year",
        regex=r"FY\d{2,4}",
        date_format="FY%Y",
        description="Fiscal year: FY2025 or FY25",
    ),
    # Underscore separated (common in file names)
    DatePattern(
        name="underscore_ymd",
        regex=r"\d{4}_\d{2}_\d{2}",
        date_format="%Y_%m_%d",
        description="Underscore separated: 2025_09_30",
    ),
    DatePattern(
        name="underscore_dmy",
        regex=r"\d{2}_\d{2}_\d{4}",
        date_format="%d_%m_%Y",
        description="Underscore DMY: 30_09_2025",
    ),
    # Compact formats
    DatePattern(
        name="compact_ymd",
        regex=r"(?<!\d)\d{4}\d{2}\d{2}(?!\d)",
        date_format="%Y%m%d",
        description="Compact: 20250930",
    ),
    # With time (datetime)
    DatePattern(
        name="iso_datetime",
        regex=r"\d{4}-\d{2}-\d{2}[T_\s]\d{2}[:\-]\d{2}[:\-]\d{2}",
        date_format="%Y-%m-%d %H:%M:%S",
        description="ISO datetime: 2025-09-30T14:30:00",
        transformer=lambda s: re.sub(r"[T_]", " ", re.sub(r"(?<=\d)-(?=\d{2}:)", ":", s)),
    ),
    DatePattern(
        name="datetime_compact",
        regex=r"\d{8}[T_]\d{6}",
        date_format="%Y%m%d %H%M%S",
        description="Compact datetime: 20250930_143000",
        transformer=lambda s: s.replace("T", " ").replace("_", " "),
    ),
]


class DateExtractor:
    """
    Extracts dates from filenames using configurable patterns.
    Usage:
        extractor = DateExtractor()
        d = extractor.extract("Fee_Report_2025-09-30.xlsx")
        # Returns: datetime.date(2025, 9, 30)
        dt = extractor.extract("Fee_Report_2025-09-30.xlsx", default="datetime")
        # Returns: datetime.datetime(2025, 9, 30, 0, 0)
        # In Polars:
        # df.with_columns(pl.lit(d).cast(pl.Date).alias("report_date"))
    """

    def __init__(
        self,
        patterns: list[DatePattern] | None = None,
        additional_patterns: list[DatePattern] | None = None,
    ) -> None:
        self._logger = get_logger(__name__)
        self.patterns = patterns if patterns is not None else COMMON_DATE_PATTERNS.copy()
        if additional_patterns:
            self.patterns.extend(additional_patterns)

    def extract(
        self,
        filename: str,
        default: DateReturn = "date",
        remove_extension: bool = True,
        raise_on_failure: bool = True,
    ) -> AnyDateReturn | None:
        """
        Extract date from filename.



        Args:

            filename: Filename to extract date from

            default: "date" | "datetime" | "polars_date" | "polars_datetime"

            remove_extension: Remove file extension before extraction

            raise_on_failure: Raise exception if no date found



        Returns:

            Extracted date/datetime (or Polars scalar when requested), else None.

        """

        text = filename

        if remove_extension:
            text = re.sub(
                r"\.(xlsx?|csv|xlsb|parquet|json|txt)$",
                "",
                filename,
                flags=re.IGNORECASE,
            )

        for pattern in self.patterns:
            result = pattern.extract(text, default=default)

            if result is not None:
                return result

        self._logger.debug("pattern_matching_failed", filename=filename)

        if raise_on_failure:
            raise DateExtractionError(
                f"Could not extract date from filename: {filename}",
                filename=filename,
                patterns_tried=len(self.patterns),
            )

        return None

    def extract_all(
        self,
        filename: str,
        default: DateReturn = "date",
        remove_extension: bool = True,
    ) -> list[tuple[str, AnyDateReturn]]:
        """

        Extract all matching dates from filename.



        Returns:

            List of (pattern_name, extracted_value) tuples.

        """

        text = filename

        if remove_extension:
            text = re.sub(
                r"\.(xlsx?|csv|xlsb|parquet|json|txt)$",
                "",
                filename,
                flags=re.IGNORECASE,
            )

        out: list[tuple[str, AnyDateReturn]] = []

        for pattern in self.patterns:
            result = pattern.extract(text, default=default)

            if result is not None:
                out.append((pattern.name, result))

        return out

    def extract_with_pattern(
        self,
        filename: str,
        pattern_name: str,
        default: DateReturn = "date",
        remove_extension: bool = True,
    ) -> AnyDateReturn | None:
        """

        Extract date using a specific pattern by name.

        """

        pattern = next((p for p in self.patterns if p.name == pattern_name), None)

        if pattern is None:
            raise ValueError(f"Unknown pattern: {pattern_name}. Available: {self.list_patterns()}")

        text = filename

        if remove_extension:
            text = re.sub(
                r"\.(xlsx?|csv|xlsb|parquet|json|txt)$",
                "",
                filename,
                flags=re.IGNORECASE,
            )

        return pattern.extract(text, default=default)

    def list_patterns(self) -> list[str]:
        """Get list of available pattern names."""

        return [p.name for p in self.patterns]

    def describe_patterns(self) -> list[dict]:
        """Get descriptions of all patterns."""

        return [
            {
                "name": p.name,
                "regex": p.regex,
                "format": p.date_format,
                "description": p.description,
            }
            for p in self.patterns
        ]


# =========================

# Convenience wrappers

# =========================


_default_extractor: DateExtractor | None = None


def get_extractor() -> DateExtractor:
    """Get default date extractor instance."""

    global _default_extractor

    if _default_extractor is None:
        _default_extractor = DateExtractor()

    return _default_extractor


def extract_date(
    filename: str,
    default: DateReturn = "date",
    raise_on_failure: bool = False,
) -> AnyDateReturn | None:
    """

    Extract date from filename using default patterns.



    Example:

        >>> extract_date("Fee_Report_2025-09-30.xlsx")

        datetime.date(2025, 9, 30)



        >>> extract_date("sales_20250930.csv", default="datetime")

        datetime.datetime(2025, 9, 30, 0, 0)



        >>> extract_date("report_Sep_30_2025.xlsx")

        datetime.date(2025, 9, 30)

    """

    return get_extractor().extract(
        filename,
        default=default,
        raise_on_failure=raise_on_failure,
    )


def extract_date_from_path(
    path: Path | str,
    default: DateReturn = "date",
    raise_on_failure: bool = False,
) -> AnyDateReturn | None:
    """

    Extract date from file path (uses filename only).

    """

    p = Path(path) if isinstance(path, str) else path

    return extract_date(p.name, default=default, raise_on_failure=raise_on_failure)


# ============ QUARTER AND WEEK HELPERS ============


def extract_quarter(filename: str) -> tuple[int, int] | None:
    """

    Extract year and quarter from filename.



    Example:

        >>> extract_quarter("report_2025Q3.xlsx")

        (2025, 3)

    """

    m = re.search(r"(\d{4})[_\-]?Q([1-4])", filename, re.IGNORECASE)

    if m:
        return int(m.group(1)), int(m.group(2))

    return None


def quarter_to_timestamp(
    year: int,
    quarter: int,
    end_of_quarter: bool = True,
    default: DateReturn = "datetime",
) -> AnyDateReturn:
    """

    Convert year and quarter to a date/datetime (or Polars scalar).



    Args:

        year: Year

        quarter: Quarter (1-4)

        end_of_quarter: If True, return end of quarter; else start

        default: "date" | "datetime" | "polars_date" | "polars_datetime"

    """

    dt = _quarter_end_datetime(year, quarter) if end_of_quarter else _quarter_start_datetime(year, quarter)

    return _to_return(dt, default)


def extract_quarter_as_timestamp(
    filename: str,
    end_of_quarter: bool = True,
    default: AnyDateReturn | None = None,
    return_mode: DateReturn = "datetime",
) -> AnyDateReturn | None:
    """

    Extract quarter from filename and convert to date/datetime (or Polars scalar).



    Example:

        >>> extract_quarter_as_timestamp("report_2025Q3.xlsx", return_mode="date")

        datetime.date(2025, 9, 30)

    """

    result = extract_quarter(filename)

    if result:
        y, q = result

        return quarter_to_timestamp(y, q, end_of_quarter=end_of_quarter, default=return_mode)

    return default


def extract_week(filename: str) -> tuple[int, int] | None:
    """

    Extract year and week number from filename.



    Example:

        >>> extract_week("report_2025W39.xlsx")

        (2025, 39)

    """

    m = re.search(r"(\d{4})[_\-]?W(\d{2})", filename, re.IGNORECASE)

    if m:
        return int(m.group(1)), int(m.group(2))

    return None


def week_to_timestamp(year: int, week: int, default: DateReturn = "datetime") -> AnyDateReturn:
    """

    Convert year and week to Monday of that ISO week.



    Args:

        year: Year

        week: ISO week number (1-53)

        default: "date" | "datetime" | "polars_date" | "polars_datetime"

    """

    return _to_return(_iso_week_monday_datetime(year, week), default)
