"""USD-only monetary arithmetic at the legacy storage compatibility boundary.

One persisted integer quantum is exactly 100 microUSD ($0.0001).
It is a monetary unit, never a purchased credit. Stripe receives USD cents.
All public monetary amounts use integer microUSD.
"""
MICROUSD_PER_QUANTUM = 100
MICROUSD_PER_CENT = 10_000

def topup_quanta(amount_minor: int, minimum: int, maximum: int) -> int:
    if type(amount_minor) is not int or not minimum <= amount_minor <= maximum:
        raise ValueError('Top-up amount must be an integer number of cents within configured limits')
    return amount_minor * (MICROUSD_PER_CENT // MICROUSD_PER_QUANTUM)

def to_microusd(quanta: int) -> int:
    if type(quanta) is not int:
        raise ValueError('Monetary quanta must be an integer')
    return quanta * MICROUSD_PER_QUANTUM

def from_microusd(amount: int) -> int:
    if type(amount) is not int or amount < 0 or amount % MICROUSD_PER_QUANTUM:
        raise ValueError('Amount must be a nonnegative multiple of 100 microUSD')
    return amount // MICROUSD_PER_QUANTUM
