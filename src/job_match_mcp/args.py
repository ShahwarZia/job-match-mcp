"""The job tools' argument types, checked by the server against their schema.

Strings are stripped before their length is checked, so "  a " is too short.
"""

from typing import Annotated

from pydantic import Field, StringConstraints

from job_match_mcp.limits import (
    MAX_LIMIT,
    MAX_RADIUS_KM,
    MAX_REF_CHARS,
    MAX_SEARCH_TERMS,
    MAX_TERM_CHARS,
    MAX_WHERE_CHARS,
    MIN_RADIUS_KM,
    MIN_TERM_CHARS,
    MIN_WHERE_CHARS,
)

SearchTerm = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=MIN_TERM_CHARS, max_length=MAX_TERM_CHARS
    ),
]
SearchTerms = Annotated[
    list[SearchTerm], Field(min_length=1, max_length=MAX_SEARCH_TERMS)
]
Where = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=MIN_WHERE_CHARS, max_length=MAX_WHERE_CHARS
    ),
]
RadiusKm = Annotated[int, Field(ge=MIN_RADIUS_KM, le=MAX_RADIUS_KM)]
Limit = Annotated[int, Field(ge=1, le=MAX_LIMIT)]
Ref = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REF_CHARS),
]
