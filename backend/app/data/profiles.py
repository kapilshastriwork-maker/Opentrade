from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic import ValidationError

from app.schemas import (
    BacktestRequest,
    BrokerProfile,
    MarketProfile,
    ProfilesResponse,
    ProfileSummary,
    TaxProfile,
)

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
MARKETS_DIR = DATA_DIR / "profiles" / "markets"
BROKERS_DIR = DATA_DIR / "profiles" / "brokers"
TAXES_DIR = DATA_DIR / "profiles" / "taxes"
DATASETS_DIR = DATA_DIR / "datasets"
PDFS_DIR = DATA_DIR / "pdfs"


class ProfileError(ValueError):
    """Raised when a profile file is missing, malformed, or cannot be resolved."""


def _load_dir[ProfileT: (MarketProfile, BrokerProfile, TaxProfile)](
    directory: Path, model: type[ProfileT]
) -> list[ProfileT]:
    if not directory.is_dir():
        raise ProfileError(f"profile directory not found: {directory}")
    profiles: list[ProfileT] = []
    for path in sorted(directory.glob("*.json")):
        try:
            profiles.append(model.model_validate_json(path.read_text(encoding="utf-8")))
        except ValidationError as exc:
            raise ProfileError(f"invalid profile {path.name}: {exc}") from exc
    if not profiles:
        raise ProfileError(f"no profiles found in {directory}")
    return profiles


def load_markets() -> list[MarketProfile]:
    return _load_dir(MARKETS_DIR, MarketProfile)


def load_brokers() -> list[BrokerProfile]:
    return _load_dir(BROKERS_DIR, BrokerProfile)


def load_taxes() -> list[TaxProfile]:
    return _load_dir(TAXES_DIR, TaxProfile)


def _resolve[ProfileT: (MarketProfile, BrokerProfile, TaxProfile)](
    profiles: list[ProfileT],
    profile_id: str,
    as_of: date,
    kind: str,
) -> ProfileT:
    candidates = [
        profile
        for profile in profiles
        if profile.id == profile_id and profile.effective_from <= as_of
    ]
    if not candidates:
        available = sorted({profile.id for profile in profiles})
        raise ProfileError(
            f"no {kind} profile {profile_id!r} effective on or before {as_of.isoformat()}; "
            f"available: {available}"
        )
    latest_date = max(profile.effective_from for profile in candidates)
    latest = [profile for profile in candidates if profile.effective_from == latest_date]
    if len(latest) > 1:
        raise ProfileError(
            f"duplicate {kind} profile {profile_id!r} for effective_from {latest_date.isoformat()}"
        )
    return latest[0]


def resolve_market(profile_id: str, as_of: date) -> MarketProfile:
    return _resolve(load_markets(), profile_id, as_of, "market")


def resolve_broker(profile_id: str, as_of: date) -> BrokerProfile:
    return _resolve(load_brokers(), profile_id, as_of, "broker")


def resolve_tax(profile_id: str, as_of: date) -> TaxProfile:
    return _resolve(load_taxes(), profile_id, as_of, "tax")


def resolve_profiles(
    request: BacktestRequest,
    as_of: date,
) -> tuple[MarketProfile, BrokerProfile, TaxProfile]:
    market = request.market
    if request.market_id is not None:
        market = resolve_market(request.market_id, as_of)
    broker = request.broker
    if request.broker_id is not None:
        broker = resolve_broker(request.broker_id, as_of)
    tax = request.tax
    if request.tax_id is not None:
        tax = resolve_tax(request.tax_id, as_of)
    return market, broker, tax


def _summaries(
    profiles: list[MarketProfile] | list[BrokerProfile] | list[TaxProfile],
) -> list[ProfileSummary]:
    latest: dict[str, ProfileSummary] = {}
    for profile in profiles:
        current = latest.get(profile.id)
        if current is None or profile.effective_from > current.effective_from:
            latest[profile.id] = ProfileSummary(
                id=profile.id,
                name=profile.name,
                effective_from=profile.effective_from,
            )
    return sorted(latest.values(), key=lambda summary: summary.id)


def list_bundled_datasets() -> list[str]:
    if not DATASETS_DIR.is_dir():
        return []
    return sorted(path.name for path in DATASETS_DIR.glob("*.csv"))


def list_bundled_pdfs() -> list[str]:
    if not PDFS_DIR.is_dir():
        return []
    return sorted(path.name for path in PDFS_DIR.glob("*.pdf"))


def profiles_overview() -> ProfilesResponse:
    return ProfilesResponse(
        markets=_summaries(load_markets()),
        brokers=_summaries(load_brokers()),
        taxes=_summaries(load_taxes()),
        datasets=list_bundled_datasets(),
        pdfs=list_bundled_pdfs(),
    )
