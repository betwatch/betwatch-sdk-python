"""Closed public vocabularies.

Field types are these Literals so `event.status == "resulted"` is a type
error (`final` is the public value). Named members exist for hand-written
code and autocomplete: `event.status == EventStatuses.OPEN`.
"""

from __future__ import annotations

from typing import Final, Literal, TypeAlias

# Open across racing disciplines (`thoroughbred`, `greyhound`, `harness`) and
# sports (`soccer`, `basketball`, etc.).
RequestSport: TypeAlias = str
Sport: TypeAlias = str


class Sports:
    THOROUGHBRED: Final = "thoroughbred"
    GREYHOUND: Final = "greyhound"
    HARNESS: Final = "harness"
    SOCCER: Final = "soccer"
    BASKETBALL: Final = "basketball"
    UNKNOWN: Final = "unknown"


RACING_SPORTS: frozenset[str] = frozenset(
    {
        Sports.THOROUGHBRED,
        Sports.GREYHOUND,
        Sports.HARNESS,
    }
)


RequestEventStatus: TypeAlias = Literal[
    "scheduled",
    "open",
    "in_progress",
    "closed",
    "interim",
    "final",
    "abandoned",
    "cancelled",
    "postponed",
]
EventStatus: TypeAlias = Literal[
    "scheduled",
    "open",
    "in_progress",
    "closed",
    "interim",
    "final",
    "abandoned",
    "cancelled",
    "postponed",
    "unknown",
]


class EventStatuses:
    SCHEDULED: Final = "scheduled"
    OPEN: Final = "open"
    IN_PROGRESS: Final = "in_progress"
    CLOSED: Final = "closed"
    INTERIM: Final = "interim"
    FINAL: Final = "final"
    ABANDONED: Final = "abandoned"
    CANCELLED: Final = "cancelled"
    POSTPONED: Final = "postponed"
    UNKNOWN: Final = "unknown"


LIVE_EVENT_STATUSES: frozenset[EventStatus] = frozenset(
    {
        EventStatuses.SCHEDULED,
        EventStatuses.OPEN,
        EventStatuses.IN_PROGRESS,
        EventStatuses.CLOSED,
        EventStatuses.INTERIM,
    }
)

SETTLED_EVENT_STATUSES: frozenset[EventStatus] = frozenset(
    {
        EventStatuses.FINAL,
        EventStatuses.ABANDONED,
        EventStatuses.CANCELLED,
        EventStatuses.POSTPONED,
        EventStatuses.UNKNOWN,
    }
)

ResultState: TypeAlias = Literal["provisional", "final", "unknown"]


class ResultStates:
    PROVISIONAL: Final = "provisional"
    FINAL: Final = "final"
    UNKNOWN: Final = "unknown"


DeductionKind: TypeAlias = Literal["official", "unanimous", "range", "unknown"]


class DeductionKinds:
    OFFICIAL: Final = "official"
    UNANIMOUS: Final = "unanimous"
    RANGE: Final = "range"
    UNKNOWN: Final = "unknown"


RequestSourceKind: TypeAlias = Literal["bookmaker", "tote", "exchange"]
SourceKind: TypeAlias = Literal["bookmaker", "tote", "exchange", "unknown"]


class SourceKinds:
    BOOKMAKER: Final = "bookmaker"
    TOTE: Final = "tote"
    EXCHANGE: Final = "exchange"
    UNKNOWN: Final = "unknown"


SourceStatus: TypeAlias = Literal["active", "inactive", "degraded", "unknown"]


class SourceStatuses:
    ACTIVE: Final = "active"
    INACTIVE: Final = "inactive"
    DEGRADED: Final = "degraded"
    UNKNOWN: Final = "unknown"


RequestPriceKind: TypeAlias = Literal["fixed", "tote", "exchange"]
PriceKind: TypeAlias = Literal["fixed", "tote", "exchange", "unknown"]


class PriceKinds:
    FIXED: Final = "fixed"
    TOTE: Final = "tote"
    EXCHANGE: Final = "exchange"
    UNKNOWN: Final = "unknown"


UnavailableReason: TypeAlias = Literal[
    "not_offered",
    "stale",
    "suspended",
    "placeholder",
    "race_closed",
    "unknown",
]


class UnavailableReasons:
    NOT_OFFERED: Final = "not_offered"
    STALE: Final = "stale"
    SUSPENDED: Final = "suspended"
    PLACEHOLDER: Final = "placeholder"
    RACE_CLOSED: Final = "race_closed"
    UNKNOWN: Final = "unknown"


ResyncReason: TypeAlias = Literal[
    "entity_merged",
    "stream_reset",
    "scope_changed",
    "cursor_expired",
    "unknown",
]


class ResyncReasons:
    ENTITY_MERGED: Final = "entity_merged"
    STREAM_RESET: Final = "stream_reset"
    SCOPE_CHANGED: Final = "scope_changed"
    CURSOR_EXPIRED: Final = "cursor_expired"
    UNKNOWN: Final = "unknown"


CompetitorKind: TypeAlias = Literal["animal", "team", "person", "unknown"]


class CompetitorKinds:
    ANIMAL: Final = "animal"
    TEAM: Final = "team"
    PERSON: Final = "person"
    UNKNOWN: Final = "unknown"


FixtureFormat: TypeAlias = Literal["teams", "head_to_head", "field", "unknown"]


class FixtureFormats:
    TEAMS: Final = "teams"
    HEAD_TO_HEAD: Final = "head_to_head"
    FIELD: Final = "field"
    UNKNOWN: Final = "unknown"


MarketSubjectKind: TypeAlias = Literal["team", "player", "unknown"]
MarketSubjectSide: TypeAlias = Literal["home", "away", "unknown"]


# Racing markets are "win" / "place"; sports markets use canonical keys like
# "match_result", "handicap:-0.5", "total:2.5", "player_prop:points:24.5:lebron_james".
RequestMarket: TypeAlias = str
MarketKey: TypeAlias = str


class MarketKeys:
    WIN: Final = "win"
    PLACE: Final = "place"
    UNKNOWN: Final = "unknown"


MarketState: TypeAlias = Literal["unsettled", "settled", "void", "unknown"]


class MarketStates:
    UNSETTLED: Final = "unsettled"
    SETTLED: Final = "settled"
    VOID: Final = "void"
    UNKNOWN: Final = "unknown"


OddsStatus: TypeAlias = Literal["open", "suspended", "withdrawn", "settled", "unknown"]


class OddsStatuses:
    OPEN: Final = "open"
    SUSPENDED: Final = "suspended"
    WITHDRAWN: Final = "withdrawn"
    SETTLED: Final = "settled"
    UNKNOWN: Final = "unknown"


CoverageStatus: TypeAlias = Literal["open", "suspended", "closed", "unknown"]


class CoverageStatuses:
    OPEN: Final = "open"
    SUSPENDED: Final = "suspended"
    CLOSED: Final = "closed"
    UNKNOWN: Final = "unknown"


ExchangeMarketState: TypeAlias = Literal["open", "suspended", "closed", "inactive", "unknown"]


class ExchangeMarketStates:
    OPEN: Final = "open"
    SUSPENDED: Final = "suspended"
    CLOSED: Final = "closed"
    INACTIVE: Final = "inactive"
    UNKNOWN: Final = "unknown"


ExchangeOutcomeState: TypeAlias = Literal[
    "active", "removed", "winner", "loser", "closed", "unknown"
]


class ExchangeOutcomeStates:
    ACTIVE: Final = "active"
    REMOVED: Final = "removed"
    WINNER: Final = "winner"
    LOSER: Final = "loser"
    CLOSED: Final = "closed"
    UNKNOWN: Final = "unknown"


Surface: TypeAlias = Literal["turf", "all_weather", "dirt", "sand", "synthetic", "unknown"]


class Surfaces:
    TURF: Final = "turf"
    ALL_WEATHER: Final = "all_weather"
    DIRT: Final = "dirt"
    SAND: Final = "sand"
    SYNTHETIC: Final = "synthetic"
    UNKNOWN: Final = "unknown"


RequestDividendPool: TypeAlias = Literal[
    "win", "place", "quinella", "exacta", "duet", "trifecta", "first4"
]
DividendPool: TypeAlias = Literal[
    "win", "place", "quinella", "exacta", "duet", "trifecta", "first4", "unknown"
]


class DividendPools:
    WIN: Final = "win"
    PLACE: Final = "place"
    QUINELLA: Final = "quinella"
    EXACTA: Final = "exacta"
    DUET: Final = "duet"
    TRIFECTA: Final = "trifecta"
    FIRST4: Final = "first4"
    UNKNOWN: Final = "unknown"


IncludeFlag: TypeAlias = Literal[
    "coverage", "dividends", "profile", "notes", "history", "firstFull"
]
EventIncludeFlag: TypeAlias = Literal["coverage", "dividends", "firstFull"]
ScopeSnapshotIncludeFlag: TypeAlias = Literal[
    "coverage", "dividends", "profile", "notes", "firstFull"
]
SummaryIncludeFlag: TypeAlias = Literal["coverage", "dividends", "profile", "notes", "firstFull"]
EntrantIncludeFlag: TypeAlias = Literal["profile", "notes"]
MeetingIncludeFlag: TypeAlias = Literal["events"]
OddsIncludeFlag: TypeAlias = Literal["history", "settled", "coverage", "firstFull"]
SourceIncludeFlag: TypeAlias = Literal["firstFull"]
OddsDepth: TypeAlias = Literal["full", "top"]
ResponseOddsDepth: TypeAlias = Literal["full", "top", "unknown"]


class IncludeFlags:
    COVERAGE: Final = "coverage"
    DIVIDENDS: Final = "dividends"
    PROFILE: Final = "profile"
    NOTES: Final = "notes"
    FIRST_FULL: Final = "firstFull"
    HISTORY: Final = "history"
    SETTLED: Final = "settled"
    EVENTS: Final = "events"


class OddsDepths:
    FULL: Final = "full"
    TOP: Final = "top"
    UNKNOWN: Final = "unknown"


SnapshotMode: TypeAlias = Literal["full", "none"]


class SnapshotModes:
    FULL: Final = "full"
    NONE: Final = "none"


StreamFrameKind: TypeAlias = Literal["event", "market", "entrant", "odds", "coverage"]


class StreamFrameKinds:
    EVENT: Final = "event"
    MARKET: Final = "market"
    ENTRANT: Final = "entrant"
    ODDS: Final = "odds"
    COVERAGE: Final = "coverage"


StreamCompression: TypeAlias = Literal["gzip", "zstd"]


class BudgetHeaders:
    """Response headers carrying the two budgets, as declared by the contract.

    Every `/v2` response declares the rate-limit headers; `COST` reports the
    quota units charged by metered REST calls (`0` waived, `1` standard, `2`
    with `include=history`); `RETRY_AFTER` is declared on 429 and 503.
    `MONTHLY_RESET` is an RFC 3339 instant — the rest are integers, and `RESET`
    is *seconds remaining*, not a timestamp.
    """

    LIMIT: Final[str] = "X-RateLimit-Limit"
    REMAINING: Final[str] = "X-RateLimit-Remaining"
    RESET: Final[str] = "X-RateLimit-Reset"
    COST: Final[str] = "X-RateLimit-Cost"
    MONTHLY_LIMIT: Final[str] = "X-RateLimit-Monthly-Limit"
    MONTHLY_USED: Final[str] = "X-RateLimit-Monthly-Used"
    MONTHLY_REMAINING: Final[str] = "X-RateLimit-Monthly-Remaining"
    MONTHLY_RESET: Final[str] = "X-RateLimit-Monthly-Reset"
    RETRY_AFTER: Final[str] = "Retry-After"
    RATELIMIT: Final[str] = "RateLimit"
    RATELIMIT_POLICY: Final[str] = "RateLimit-Policy"


class ErrorCodes:
    """Stable `code` members of an RFC 9457 problem document.

    Branch on these, never on `title` or `detail`. Unlike the other
    vocabularies here this one is deliberately not a Literal: the contract only
    grows, so `APIStatusError.code` stays `str` and an unrecognised code reaches
    you intact rather than failing to decode.
    """

    AUTHENTICATION_REQUIRED: Final[str] = "authentication_required"
    SCOPE_REQUIRED: Final[str] = "scope_required"
    PLAN_REQUIRED: Final[str] = "plan_required"
    ENTITLEMENT_EMPTY: Final[str] = "entitlement_empty"
    ACCOUNT_DISABLED: Final[str] = "account_disabled"
    IP_NOT_ALLOWED: Final[str] = "ip_not_allowed"
    RATE_LIMITED: Final[str] = "rate_limited"
    QUOTA_EXCEEDED: Final[str] = "quota_exceeded"
    QUOTA_UNAVAILABLE: Final[str] = "quota_unavailable"
    INVALID_REQUEST: Final[str] = "invalid_request"
    INVALID_FILTER: Final[str] = "invalid_filter"
    FILTER_REQUIRED: Final[str] = "filter_required"
    NOT_FOUND: Final[str] = "not_found"
    METHOD_NOT_ALLOWED: Final = "method_not_allowed"
    UNSUPPORTED_MEDIA_TYPE: Final = "unsupported_media_type"
    COMPRESSION_REQUIRED: Final = "compression_required"
    STREAM_UNAVAILABLE: Final = "stream_unavailable"
    STREAM_LIMIT: Final[str] = "stream_limit"
    CURSOR_EXPIRED: Final[str] = "cursor_expired"
    CURSOR_SCOPE_CHANGED: Final[str] = "cursor_scope_changed"
    INTERNAL_ERROR: Final[str] = "internal_error"
    UNAVAILABLE: Final[str] = "unavailable"
