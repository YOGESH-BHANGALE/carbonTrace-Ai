"""Pydantic request and response contracts for CarbonTrace AI API."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ScenarioName = Literal[
    "normal",
    "filler_idle",
    "excess_pasteurizer_steam",
    "degraded_pump",
    "fixture_reference",
    "fixture_steam_loss",
]


class CreateRunRequest(BaseModel):
    scenario: ScenarioName = "excess_pasteurizer_steam"
    seed: int = Field(default=42, ge=0, le=999999)
    replay_speed: float = Field(default=20.0, gt=0.0, le=120.0)
    auto_play: bool = False
    start_at_end: bool = True
    batch_id: Optional[str] = None


class ControlRunRequest(BaseModel):
    action: Literal["play", "pause", "step", "seek", "speed"]
    step_seconds: int = Field(default=1, ge=1, le=600)
    cursor_idx: Optional[int] = Field(default=None, ge=0)
    replay_speed: Optional[float] = Field(default=None, gt=0.0, le=120.0)


class WhatIfRequest(BaseModel):
    recovery_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    idle_reduction_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    reference_pasteurizer_steam_kg: Optional[float] = Field(default=None, ge=0.0)
    mode: str = "steam_recovery"


class UpdateFactorsRequest(BaseModel):
    grid_ef: float = Field(gt=0.0, le=5.0)
    gas_ef: float = Field(gt=0.0, le=5.0)
    grid_tariff: float = Field(ge=0.0, le=500.0)
    gas_tariff: float = Field(ge=0.0, le=500.0)
    steam_delta_h_kj_per_kg: float = Field(gt=100.0, le=4000.0)
    boiler_efficiency: float = Field(gt=0.1, le=1.0)
    notes: Optional[str] = "User-updated illustrative assumption"
