import pytest
from app.core.sensor_calibration import fit_linear, apply_temperature_offset

def test_linear_calibration():
    fit=fit_linear([(1,2),(2,4),(3,6)])
    assert fit.slope==pytest.approx(2)
    assert fit.convert(4)==pytest.approx(8)
    assert fit.r_squared==pytest.approx(1)
    assert fit.rmse==pytest.approx(0)
    assert fit.max_abs_residual==pytest.approx(0)


def test_linear_calibration_residuals_three_point():
    fit=fit_linear([(1.0,4.0),(2.0,7.0),(3.0,10.2)])
    assert fit.points==3
    assert len(fit.residuals)==3
    assert fit.rmse > 0
    assert fit.max_abs_residual >= fit.rmse

def test_invalid_calibration():
    with pytest.raises(ValueError): fit_linear([(1,2)])
    with pytest.raises(ValueError): fit_linear([(1,2),(1,3)])

def test_temperature_offset():
    assert apply_temperature_offset(24.5,.5)==25
