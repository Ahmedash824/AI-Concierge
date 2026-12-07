"""Pydantic schemas for `tenant.yaml` and `catalog.yaml`.

Every client-specific value lives in these files; code never branches on a tenant id.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator, model_validator

TENANT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
Language = Literal["ar", "en"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LocalizedText(_Strict):
    """Text in each supported language. At least one language is required."""

    en: str | None = None
    ar: str | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> LocalizedText:
        if not (self.en or self.ar):
            raise ValueError("at least one of 'en' or 'ar' is required")
        return self

    def get(self, lang: str, fallback: str = "en") -> str:
        return getattr(self, lang, None) or getattr(self, fallback, None) or self.en or self.ar or ""


class Branding(_Strict):
    primary_color: str = "#1F3A5F"
    accent_color: str = "#C8A15A"
    background_color: str = "#FAF7F2"
    logo: str | None = None  # path relative to tenant folder, or absolute URL
    hero_image: str | None = None
    font_family: str | None = None

    @field_validator("primary_color", "accent_color", "background_color")
    @classmethod
    def _hex(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError(f"expected a #RRGGBB color, got {value!r}")
        return value


class Channels(_Strict):
    email: list[EmailStr] = Field(default_factory=list)
    whatsapp: str | None = None  # international format digits, e.g. "201001234567"
    webhook: HttpUrl | None = None

    @field_validator("whatsapp")
    @classmethod
    def _digits(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = re.sub(r"\D", "", value)
        if not 8 <= len(digits) <= 15:
            raise ValueError("whatsapp must be a full international number")
        return digits


class Department(_Strict):
    id: str
    name: LocalizedText
    description: LocalizedText | None = None
    keywords: list[str] = Field(default_factory=list)
    channels: Channels = Field(default_factory=Channels)
    required_fields: list[str] = Field(default_factory=lambda: ["name", "phone"])


class TenantConfig(_Strict):
    id: str
    name: LocalizedText
    tagline: LocalizedText | None = None
    languages: list[Language] = Field(default_factory=lambda: ["en", "ar"], min_length=1)
    default_language: Language = "en"
    timezone: str = "UTC"
    greeting: LocalizedText
    tone: str = "warm, concise, professional"
    branding: Branding = Field(default_factory=Branding)
    departments: list[Department] = Field(default_factory=list)
    default_department: str | None = None
    contact: dict[str, str] = Field(default_factory=dict)

    @field_validator("id")
    @classmethod
    def _valid_id(cls, value: str) -> str:
        if not TENANT_ID_RE.match(value):
            raise ValueError("tenant id must be lowercase letters, digits and dashes")
        return value

    @model_validator(mode="after")
    def _consistency(self) -> TenantConfig:
        if self.default_language not in self.languages:
            raise ValueError("default_language must be one of languages")
        ids = [d.id for d in self.departments]
        if len(ids) != len(set(ids)):
            raise ValueError("department ids must be unique")
        if self.default_department and self.default_department not in ids:
            raise ValueError("default_department must match a department id")
        return self

    def department(self, dept_id: str) -> Department | None:
        return next((d for d in self.departments if d.id == dept_id), None)


class CatalogItem(_Strict):
    id: str
    category: str
    title: LocalizedText
    description: LocalizedText | None = None
    image: str | None = None
    price_from: float | None = None
    currency: str | None = None
    price_unit: LocalizedText | None = None  # e.g. "per night"
    tags: list[str] = Field(default_factory=list)
    department: str | None = None
    attributes: dict[str, str] = Field(default_factory=dict)


class Catalog(_Strict):
    categories: dict[str, LocalizedText] = Field(default_factory=dict)
    items: list[CatalogItem] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> Catalog:
        ids = [i.id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("catalog item ids must be unique")
        return self
