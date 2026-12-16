"""Shared parameter types and annotations for tool definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

from arcticdata_mcp.client import DataONEClient
from arcticdata_mcp.config import Settings

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True, idempotent_hint=True)


@dataclass
class ToolContext:
    settings: Settings
    client: DataONEClient


Rows = Annotated[
    int,
    Field(
        ge=0,
        le=100,
        description="Number of results to return (max 100). When the user asks for all matches, set it to cover "
        "numFound, and page with start past 100.",
    ),
]
Start = Annotated[int, Field(ge=0, description="Zero-based offset for paging through results.")]
Sort = Annotated[
    Literal["relevance", "newest", "oldest", "published_newest", "title", "size_desc", "size_asc"],
    Field(description="Result ordering."),
]
LatestOnly = Annotated[
    bool,
    Field(description="Only return the latest version of each object (exclude obsoleted versions)."),
]
Pid = Annotated[
    str,
    Field(description="DataONE identifier (PID), e.g. 'doi:10.18739/A2...' or 'urn:uuid:...'."),
]
DateStr = Annotated[
    str | None,
    Field(description="Date as YYYY, YYYY-MM, YYYY-MM-DD, ISO-8601, or Solr date math like 'NOW-1YEAR'."),
]
Lat = Annotated[float, Field(ge=-90, le=90, description="Latitude in WGS84 degrees.")]
Lon = Annotated[float, Field(ge=-180, le=180, description="Longitude in WGS84 degrees.")]
AuthorRole = Annotated[
    Literal["any", "creator", "last_name", "investigator"],
    Field(description="Narrow author to dataset creators, author surnames only, or PIs/associated parties."),
]
RecordDateField = Annotated[
    Literal["datePublished", "dateUploaded", "dateModified"],
    Field(
        description="Which record date record_date_from/record_date_to filter on; pass it explicitly. "
        "datePublished (default): when the dataset was published; about 30% of records have none and are left "
        "out. dateUploaded: when the current version was uploaded, so older datasets re-uploaded since then match "
        "too; use it for what's new. dateModified: when the record's system metadata last changed."
    ),
]
# search_datasets and search_portal_datasets share this, so one call means the same in both.
RECORD_DATE_DEFAULT = "datePublished"
