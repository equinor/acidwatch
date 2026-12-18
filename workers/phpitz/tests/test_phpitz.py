import pytest

from acidwatch_worker_phpitz.parsing import parse_float, parse_output
from acidwatch_worker_phpitz.runner import COMPONENTS, render_input


def test_parse_float_without_exponent_marker():
    assert parse_float("1.234-100") == pytest.approx(1.234e-100)


def test_parse_output_phase_reactions():
    text = """ CO2 PHASE REACTIONS
 Comp   Feed   Equil   ppm
 ---------------------------
 CO2   999959.0   999959.0   999956.4
 H2O   5.0   12.6   12.6
 ===========================
"""
    result = parse_output(text)
    assert result["phase_reactions"]["H2O"] == {
        "feed_mol": 5.0,
        "equil_mol": 12.6,
        "equil_ppm": 12.6,
    }
    assert result["raw"] == text


def test_render_input_fills_co2_and_orders_components():
    lines = render_input({"h2o": 5, "O2": 5}, 25.0, 50.0, True, False, 2).split("\n")
    values = [line.strip() for line in lines if line.strip()]
    assert values[3:5] == ["1", "0"]
    assert values[24].split() == ["50.0", "25.0"]
    amounts = dict(zip(COMPONENTS, map(float, values[25:45])))
    assert amounts["CO2"] == 999990.0
    assert amounts["H2O"] == 5.0
    assert amounts["N2"] == 0.0
    assert values[45:] == ["1", "2"]
