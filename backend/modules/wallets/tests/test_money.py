import pytest
from modules.wallets.domain.money import topup_quanta, to_microusd, from_microusd

@pytest.mark.parametrize('cents',[100,1000,1001,2500,100000])
def test_topup_preserves_exact_dollars(cents):
    assert to_microusd(topup_quanta(cents,100,100000)) == cents*10000

@pytest.mark.parametrize('bad',[True,0,99,-10,100001,10.25,'1000'])
def test_topup_rejects_invalid_amounts(bad):
    with pytest.raises(ValueError):
        topup_quanta(bad,100,100000)

def test_subcent_amounts_and_negative_ledger_entries():
    assert to_microusd(1)==100
    assert to_microusd(-25)==-2500
    assert from_microusd(10_000_000)==100_000
    with pytest.raises(ValueError):
        from_microusd(101)
