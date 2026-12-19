import pytest
from modules.object_storage.domain.pricing import charge_quanta, GB_MONTH_BYTE_SECONDS

def test_decimal_usd_storage_and_operations():
    assert charge_quanta(100 * GB_MONTH_BYTE_SECONDS, 100_000, 1_000_000, 30_000, 5_000_000, 500_000) == 40_000

def test_zero_and_minimum_wallet_quantum():
    assert charge_quanta(0, 0, 0, 30_000, 5_000_000, 500_000) == 0
    assert charge_quanta(1, 0, 0, 30_000, 5_000_000, 500_000) == 1
    assert charge_quanta(0, 1, 0, 30_000, 5_000_000, 500_000) == 1

@pytest.mark.parametrize("invalid", [-1, True, 1.5])
def test_invalid_usage(invalid):
    with pytest.raises(ValueError):
        charge_quanta(invalid, 0, 0, 1, 1, 1)

def test_huge_amount_rejected():
    with pytest.raises(ValueError):
        charge_quanta(10**38, 0, 0, 10**9, 0, 0)
