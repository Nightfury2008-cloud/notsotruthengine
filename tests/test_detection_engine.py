from app.core.detection_engine import evaluate

EXP={"ph":7.,"ec":1000.,"temperature":25.}
TOL={"ph":.5,"ec":100.,"temperature":1.}
CAL={"ph":True,"ec":True}

def test_normal_and_boundary():
    assert evaluate({"ph":7.5,"ec":1100,"temperature":26},EXP,TOL,calibration=CAL).overall_status=="NORMAL"

def test_just_outside_and_signed_residuals():
    r=evaluate({"ph":6.499,"ec":1000,"temperature":25},EXP,TOL,calibration=CAL)
    assert r.overall_status=="ANOMALY"
    assert r.parameters["ph"].residual < 0
    r=evaluate({"ph":7.501,"ec":1000,"temperature":25},EXP,TOL,calibration=CAL)
    assert r.parameters["ph"].residual > 0

def test_missing_invalid_and_uncalibrated_never_normal():
    assert evaluate({"ph":None,"ec":1000,"temperature":25},EXP,TOL,calibration=CAL).overall_status=="NO_DATA"
    assert evaluate({"ph":7,"ec":1000,"temperature":25},EXP,TOL,calibration={"ph":False,"ec":True}).overall_status=="UNCALIBRATED"
    assert evaluate({"ph":None,"ec":1000,"temperature":25},EXP,TOL,
                    validity={"ph":True,"ec":True,"temperature":True},
                    calibration={"ph":False,"ec":True}).overall_status=="UNCALIBRATED"

def test_invalid_sensor_never_gets_residual_or_integrity_anomaly():
    result=evaluate({"ph":0,"ec":1000,"temperature":25},EXP,TOL,
                    validity={"ph":False,"ec":True,"temperature":True},calibration=CAL)
    assert result.overall_status=="SENSOR_ERROR"
    assert result.parameters["ph"].status=="SENSOR_ERROR"
    assert result.parameters["ph"].residual is None

def test_missing_value_with_valid_flag_is_no_data_without_residual():
    result=evaluate({"ph":None,"ec":1000,"temperature":25},EXP,TOL,
                    validity={"ph":True,"ec":True,"temperature":True},calibration=CAL)
    assert result.overall_status=="NO_DATA"
    assert result.parameters["ph"].residual is None

def test_disconnection_takes_precedence_and_disables_residuals():
    result=evaluate({"ph":0,"ec":1000,"temperature":25},EXP,TOL,
                    validity={"ph":False,"ec":True,"temperature":True},calibration=CAL,connected=False)
    assert result.overall_status=="DEVICE_DISCONNECTED"
    assert all(parameter.residual is None for parameter in result.parameters.values())

def test_negative_tolerance_is_insufficient():
    assert evaluate({"ph":7,"ec":1000,"temperature":25},EXP,{**TOL,"ph":-1},calibration=CAL).overall_status=="INSUFFICIENT DATA"
