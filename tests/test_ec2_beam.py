import pytest
from src.codes.ec2_beam import BeamInput, design_simply_supported_beam_ec2


def test_standard_singly_reinforced_beam():
    beam = BeamInput(
        span_m=6.0,
        width_mm=300,
        depth_mm=550,
        cover_mm=30,
        link_dia_mm=10,
        main_bar_dia_mm=20,
        gk_kn_m=20.0,
        qk_kn_m=12.0,
        fck_mpa=30.0,
        fyk_mpa=500.0,
    )
    res = design_simply_supported_beam_ec2(beam)

    # Hand-check verification:
    # w_Ed = 1.35(20) + 1.50(12) = 27 + 18 = 45.0 kN/m
    # M_Ed = 45 * 6^2 / 8 = 202.5 kNm
    # d = 550 - 30 - 10 - 10 = 500 mm
    assert res.w_ed_kn_m == pytest.approx(45.0, rel=1e-3)
    assert res.m_ed_knm == pytest.approx(202.5, rel=1e-3)
    assert res.d_mm == pytest.approx(500.0, rel=1e-3)
    assert res.doubly_reinforced is False
    assert "PASS" in res.status
    assert res.as_design_mm2 > res.as_min_mm2


def test_shallow_beam_triggers_compression_steel_warning():
    beam = BeamInput(
        span_m=8.0,
        width_mm=250,
        depth_mm=400,
        gk_kn_m=25.0,
        qk_kn_m=15.0,
    )
    res = design_simply_supported_beam_ec2(beam)
    assert res.doubly_reinforced is True
    assert "Compression reinforcement required" in res.status

