from __future__ import annotations

import re
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class Author(BaseModel):
    name: str = Field(..., min_length=1)
    aff_ids: list[str] = Field(default_factory=list)
    corresponding: bool = False

    @field_validator("aff_ids", mode="before")
    @classmethod
    def _coerce_aff_ids(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        return [str(v) for v in value]


class Affiliation(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)


class Front(BaseModel):
    title: str = Field(..., min_length=1)
    title_en: Optional[str] = None
    authors: list[Author] = Field(default_factory=list)
    affiliations: list[Affiliation] = Field(default_factory=list)
    abstract: str = Field(..., min_length=1)
    abstract_en: Optional[str] = None
    keywords: list[str] = Field(default_factory=list)
    keywords_en: list[str] = Field(default_factory=list)
    doi: Optional[str] = None
    corresponding_author: Optional[str] = None
    received_date: Optional[str] = None
    accepted_date: Optional[str] = None
    article_type: Optional[str] = None

    @field_validator("keywords", "keywords_en", mode="before")
    @classmethod
    def _coerce_keywords(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [v.strip() for v in re.split(r"[;；,，、]", value) if v.strip()]
        return [str(v).strip() for v in value if str(v).strip()]


class Ref(BaseModel):
    id: str = Field(..., min_length=1)
    text: str = Field(..., min_length=1)
    year: Optional[str] = None
    doi: Optional[str] = None
    first_author: Optional[str] = None


class Extraction(BaseModel):
    front: Front
    references: list[Ref] = Field(default_factory=list)
    source_map: dict[str, list[int]] = Field(default_factory=dict)
    confidence: dict[str, float] = Field(default_factory=dict)

    @field_validator("source_map", mode="before")
    @classmethod
    def _coerce_source_map(cls, value: Any) -> dict[str, list[int]]:
        if not isinstance(value, dict):
            return {}
        cleaned: dict[str, list[int]] = {}
        for key, indices in value.items():
            if not isinstance(indices, list):
                continue
            cleaned[str(key)] = [int(i) for i in indices if isinstance(i, (int, str))]
        return cleaned

    @field_validator("confidence", mode="before")
    @classmethod
    def _coerce_confidence(cls, value: Any) -> dict[str, float]:
        if not isinstance(value, dict):
            return {}
        cleaned: dict[str, float] = {}
        for key, score in value.items():
            try:
                cleaned[str(key)] = max(0.0, min(1.0, float(score)))
            except (TypeError, ValueError):
                continue
        return cleaned


class ValidationIssue(BaseModel):
    code: str
    severity: str = "warning"  # error | warning | info
    field: Optional[str] = None
    message: str
    source_index: Optional[int] = None


class ValidationReport(BaseModel):
    ok: bool
    data: Optional[Extraction] = None
    issues: list[ValidationIssue] = Field(default_factory=list)
    stats: dict[str, Any] = Field(default_factory=dict)
