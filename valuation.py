"""Calculate gross full-year QOF value from an explicitly classified schedule."""

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class Mechanism(Enum):
    DISEASE = "disease"
    POPULATION = "population"
    CERVICAL = "cervical"


@dataclass(frozen=True)
class Indicator:
    code: str
    points: Decimal
    mechanism: Mechanism
    register: str | None = None


def full_achievement_value(indicators, point_value, cpi, disease_factors, cervical_factor):
    """Return unrounded gross value before deduction of aspiration payments.

    CPI and the cervical target-population factor must use the same reference
    date. Disease factors may be validated proxies for CQRS factors.
    """
    if not point_value.is_finite() or point_value <= 0:
        raise ValueError("Point value must be positive and finite")
    if not cpi.is_finite() or cpi <= 0:
        raise ValueError("CPI must be positive and finite")

    total = Decimal(0)
    seen = set()
    for indicator in indicators:
        if indicator.code in seen:
            raise ValueError(f"Duplicate indicator: {indicator.code}")
        seen.add(indicator.code)
        if not indicator.points.is_finite() or indicator.points < 0:
            raise ValueError(f"Invalid points: {indicator.code}")

        match indicator.mechanism:
            case Mechanism.DISEASE:
                factor = cpi * disease_factors[indicator.register]
            case Mechanism.POPULATION:
                factor = cpi
            case Mechanism.CERVICAL:
                # Annex E sets the target-population factor. Section 6(9) applies CPI.
                factor = cpi * cervical_factor
            case _:
                raise ValueError(f"Unknown payment mechanism: {indicator.code}")

        if not factor.is_finite() or factor < 0:
            raise ValueError(f"Invalid adjustment factor: {indicator.code}")
        total += indicator.points * point_value * factor

    if not seen:
        raise ValueError("Indicator schedule is empty")
    return total
