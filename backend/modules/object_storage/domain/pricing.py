"""Exact USD accounting for independently reconciled storage usage."""
from fractions import Fraction

GB_MONTH_BYTE_SECONDS = 1_000_000_000 * 30 * 86400
REQUESTS_PER_UNIT = 1_000_000
MICROUSD_PER_QUANTUM = 100

def charge_quanta(byte_seconds: int, class_a: int, class_b: int,
                   storage_rate: int, a_rate: int, b_rate: int) -> int:
    values = (byte_seconds, class_a, class_b, storage_rate, a_rate, b_rate)
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("nonnegative integer usage and rates required")
    # Rates are microUSD per GB-month and per million operations.
    # Round once per reviewed bucket/UTC day to the wallet's $0.0001 quantum.
    micros = Fraction(byte_seconds * storage_rate, GB_MONTH_BYTE_SECONDS)
    micros += Fraction(class_a * a_rate + class_b * b_rate, REQUESTS_PER_UNIT)
    q = micros / MICROUSD_PER_QUANTUM
    result = (q.numerator + q.denominator - 1) // q.denominator
    if result * MICROUSD_PER_QUANTUM > 2**53 - 1:
        raise ValueError("financial amount exceeds supported integer precision")
    return result
