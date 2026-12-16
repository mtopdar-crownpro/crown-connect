"""Acceptance criteria from FR-03, FR-04 and FR-05."""

from decimal import Decimal as D

import pytest

from app.services import calculators as c


def test_fr03_purity_adjusted_value():
    r = c.metal_value(weight=D(10), weight_unit="g", rate=D(7000), rate_unit="g",
                      reference_fineness=1000, target_fineness=916)
    assert r.metal_value == D("64120.00")
    assert r.fine_weight_g == D("9.160")


def test_fr03_direct_916_quote_not_double_adjusted():
    r = c.metal_value(weight=D(10), weight_unit="g", rate=D(6412), rate_unit="g",
                      reference_fineness=916, target_fineness=916)
    assert r.metal_value == D("64120.00")
    assert r.purity_adjusted is False


def test_fr03_troy_ounce_conversion():
    r = c.metal_value(weight=D(1), weight_unit="troy_oz", rate=D(1000), rate_unit="g",
                      reference_fineness=999, target_fineness=999)
    assert r.net_weight_g == D("31.103")
    assert r.metal_value == D("31103.48")


@pytest.mark.parametrize("kw", [{"weight": D(-1)}, {"rate": D(0)}, {"target_fineness": 0}])
def test_fr03_rejects_invalid(kw):
    args = dict(weight=D(1), weight_unit="g", rate=D(1), rate_unit="g",
                reference_fineness=999, target_fineness=999) | kw
    with pytest.raises(c.CalculationError):
        c.metal_value(**args)


def test_fr04_methods():
    assert c.making_charge(method="percentage", metal_value=D(64120),
                           percentage=D(8)).making_charge == D("5129.60")
    assert c.making_charge(method="per_gram", per_gram_fee=D(500),
                           net_weight_g=D(10)).making_charge == D("5000.00")
    assert c.making_charge(method="fixed", fixed_amount=D(750)).total == D("750.00")


def test_fr04_wastage_separate_and_discount_capped():
    r = c.making_charge(method="fixed", fixed_amount=D(500), metal_value=D(10000),
                        wastage_percent=D(2), discount=D(900))
    assert r.wastage_charge == D("200.00")
    assert r.discount == D("500.00")
    assert r.total == D("200.00")


def test_fr04_net_over_gross_rejected():
    with pytest.raises(c.CalculationError):
        c.making_charge(method="per_gram", per_gram_fee=D(1), net_weight_g=D(11),
                        gross_weight_g=D(10))


def test_fr05_sample_estimate():
    r = c.jewellery_estimate(
        gross_weight_g=D(12),
        metal_lines=[{"weight_g": "10", "rate": "7000", "reference_fineness": 1000, "fineness": 916}],
        stone_lines=[{"carat": "0.5", "rate_per_carat": "16000"}],
        making=D(5000), discount=D(1000),
        tax_lines=[{"name": "GST", "rate_percent": "3"}],
    )
    assert r.subtotal == D("76120.00")
    assert r.taxes[0].amount == D("2283.60")
    assert r.total == D("78403.60")


def test_fr05_metal_heavier_than_gross_rejected():
    with pytest.raises(c.CalculationError):
        c.jewellery_estimate(gross_weight_g=D(5), metal_lines=[
            {"weight_g": "10", "rate": "7000", "reference_fineness": 1000, "fineness": 916}],
            stone_lines=[], making=D(0))
