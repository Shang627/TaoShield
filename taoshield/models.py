"""The versioned boundary shared by the CLI, collector and local HTTP API."""

import re
from datetime import UTC
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=320)
]
Price = Annotated[Decimal, Field(ge=0, max_digits=22, decimal_places=16)]
Time = Annotated[AwareDatetime, AfterValidator(lambda d: d.astimezone(UTC))]
Count = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Task(Model):
    inputs: list[Literal["text", "image", "video", "audio"]] = Field(
        default=["text"], min_length=1
    )
    outputs: list[Literal["text"]] = Field(default=["text"], min_length=1)
    structured: bool = True
    confidential: bool = True
    context_min: Count = Field(default=8192, gt=0)
    output_min: Count = Field(default=512, gt=0)


class Usage(Model):
    input: Count = 1000
    output: Count = 200


class Policy(Model):
    mode: Literal["standard", "strict"] = "standard"
    max_common_pct: int = Field(default=0, strict=True, ge=0, le=100)
    benchmark: Literal["off", "tickets-v1"] = "off"
    min_pass_pct: int = Field(default=90, strict=True, ge=0, le=100)
    max_p95_ms: int = Field(default=6000, strict=True, ge=1, le=3600000)
    max_avg_usd: Price | None = None
    max_age_hours: int = Field(default=168, strict=True, ge=1, le=8760)

    @model_validator(mode="after")
    def check_mode(self):
        if self.mode != "strict" and self.benchmark != "off":
            raise ValueError("启用实测门槛需要严格模式")
        return self


def parse_pool(value):
    """Read the Chutes model field only. Never accept credentials or prompts."""
    if (
        not isinstance(value, str)
        or len(value) > 6600
        or any(c in value for c in "\r\n\x00")
    ):
        raise ValueError("请提供一行 Chutes 模型池")
    raw, separator, suffix = value.strip().partition(":")
    if separator and suffix not in ("latency", "throughput"):
        raise ValueError("只支持无后缀、:latency 或 :throughput")
    members = [item.strip() for item in raw.split(",")]
    if not 2 <= len(members) <= 20:
        raise ValueError("请提供 2–20 个模型 ID，账户别名请先展开")
    for item in members:
        if (
            len(item) > 320
            or not re.fullmatch(
                r"[A-Za-z0-9_][A-Za-z0-9._+@-]*(?:/[A-Za-z0-9_][A-Za-z0-9._+@-]*)*",
                item,
            )
            or item.lower().startswith(("cpk_", "sk-", "ghp_", "github_pat_"))
        ):
            raise ValueError("模型 ID 无效，请勿粘贴密钥、空项或完整请求")
    if len(set(members)) != len(members):
        raise ValueError("模型池成员不能重复")
    return members, suffix or "ordered"


class PoolConfig(Model):
    primary: Name
    backup: Name
    route: Literal["ordered", "latency", "throughput"] | None = None
    extra_members: list[Name] = Field(default=[], max_length=18)
    candidates: list[Name] = Field(default=[], max_length=18)
    task: Task = Task()
    usage: Usage = Usage()
    budget_usd: Price | None = None
    policy: Policy = Policy()

    @model_validator(mode="before")
    @classmethod
    def native_input(cls, data):
        if not isinstance(data, dict) or "model" not in data:
            return data
        if {"primary", "backup", "route", "extra_members"} & data.keys():
            raise ValueError("原生 model 和主备字段不能同时指定")
        fields = data.copy()
        members, route = parse_pool(fields.pop("model"))
        return dict(
            fields,
            primary=members[0],
            backup=members[1],
            route=route,
            extra_members=members[2:],
        )

    @property
    def members(self):
        return [self.primary, self.backup, *self.extra_members]

    @property
    def names(self):
        return [*self.members, *sorted(self.candidates)]

    @property
    def model_string(self):
        suffix = ":" + self.route if self.route in ("latency", "throughput") else ""
        return ",".join(self.members) + suffix

    def native_config(self):
        return dict(
            model=self.model_string,
            **self.model_dump(
                mode="json", exclude={"primary", "backup", "route", "extra_members"}
            ),
        )

    @model_validator(mode="after")
    def unique(self):
        if len(self.names) > 20:
            raise ValueError("模型池成员和候选合计最多 20 个")
        if self.extra_members and not self.route:
            raise ValueError("多成员请使用原生 model 字段")
        if self.route:
            if parse_pool(self.model_string)[0] != self.members:
                raise ValueError("模型池格式无效")
            for name in self.candidates:
                if parse_pool(self.primary + "," + name) != (
                    [self.primary, name],
                    "ordered",
                ):
                    raise ValueError("每个候选只能包含一个无后缀的模型 ID")
        if self.primary == self.backup:
            raise ValueError("请选择不同的备用模型")
        if len(set(self.names)) != len(self.names):
            raise ValueError("候选不能重复或包含主备模型")
        return self


class Caps(Model):
    input_modalities: list[str] | None = None
    output_modalities: list[str] | None = None
    supported_features: list[str] | None = None
    confidential_compute: bool | None = None
    context_length: Count | None = None
    max_output_length: Count | None = None


class Rates(Model):
    prompt: Price | None = None
    completion: Price | None = None


class Entry(Model):
    chute_id: UUID
    caps: Caps = Caps()
    pricing: Rates = Rates()


class Catalog(Model):
    captured_at: Time
    unavailable_candidates: list[Name] = Field(default=[], max_length=18)
    price_unit: Literal["USD/1M"] = "USD/1M"
    models: dict[Name, Entry] = Field(min_length=2, max_length=20)


class ResponseInfo(Model):
    status: int
    at: Time
    date: Time | None = None
    age: int | None = Field(default=None, ge=0)


class Observation(Model):
    started_at: Time
    version: str | None = None
    details: ResponseInfo | None = None
    means: ResponseInfo | None = None
    active: list[Name] = []
    owners: dict[Name, list[Name]] = {}
    error: str | None = None


class Frame(Model):
    frame_id: Name
    scheduled_at: Time
    targets: list[Name] = Field(min_length=1, max_length=20)
    observations: (
        dict[Name, Observation] | None
    )  # null = no frame, {} = attempted but failed


class Selection(Model):
    frame_id: Name
    hotkey: Name | None = None
    candidate: Name | None = None


class Bundle(Model):
    schema_version: Literal["1"]
    rules_version: Literal["1.0", "2.0", "3.0"]
    source: Literal["sample", "live", "trial"]
    config: PoolConfig
    catalog: Catalog
    frames: list[Frame] = Field(min_length=1, max_length=1000)
    selection: Selection
    analysis: dict[str, Any] | None = None

    @model_validator(mode="after")
    def references(self):
        seen = set()
        for frame in self.frames:
            if (
                frame.frame_id in seen
                or not set(frame.targets) <= self.catalog.models.keys()
            ):
                raise ValueError("帧编号重复或目标未在目录中")
            if not set(frame.observations or {}) <= set(frame.targets):
                raise ValueError("观测不属于本帧计划")
            seen.add(frame.frame_id)
        if self.selection.frame_id not in seen:
            raise ValueError("证据包未包含所选时点")
        if not set(self.config.names) <= self.catalog.models.keys():
            raise ValueError("配置指定的模型不在目录中")
        return self
