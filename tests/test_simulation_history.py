from app.core.simulation import Simulator
from app.core.history_manager import HistoryManager

def test_simulator_controls_faults():
    sim=Simulator(noise=0,seed=1)
    sim.start(); a=sim.next({"ph":7,"ec":1000,"temperature":25})
    assert a["ph"]==7
    sim.pause()
    try: sim.next({"ph":7,"ec":1000,"temperature":25}); assert False
    except RuntimeError: pass
    sim.resume(); sim.inject_anomaly=True
    assert sim.next({"ph":7,"ec":1000,"temperature":25})["ph"]>7
    sim.disconnected.add("ec"); assert sim.next({"ph":7,"ec":1000,"temperature":25})["validity"]["ec"] is False
    sim.stop(); sim.reset(); assert sim._seq==0

def test_history_persistence_and_filter(tmp_path):
    path=tmp_path/"history.sqlite"; db=HistoryManager(path)
    record={"timestamp":"2026-01-01T00:00:00Z","source":"simulation","ph":7,"ec":1000,"temperature":25,"validity":{"ph":True}}
    db.save_measurement(record)
    assert len(db.measurements())==1
    assert db.measurements(source="hardware").empty
    db2=HistoryManager(path); assert len(db2.measurements())==1

def test_anomaly_events_are_written_on_transition_and_recovery_only(tmp_path):
    db=HistoryManager(tmp_path/"events.sqlite")
    base={"timestamp":"2026-01-01T00:00:00Z","source":"hardware","validity":{"ph":True}}
    anomaly={"overall_status":"ANOMALY"}
    normal={"overall_status":"NORMAL"}
    fault={"overall_status":"SENSOR_ERROR"}
    db.save_measurement(base, anomaly)
    db.save_measurement({**base,"timestamp":"2026-01-01T00:00:01Z"}, anomaly)
    db.save_measurement({**base,"timestamp":"2026-01-01T00:00:02Z"}, fault)
    db.save_measurement({**base,"timestamp":"2026-01-01T00:00:02.5Z"}, fault)
    db.save_measurement({**base,"timestamp":"2026-01-01T00:00:03Z"}, anomaly)
    db.save_measurement({**base,"timestamp":"2026-01-01T00:00:04Z"}, normal)
    db.save_measurement({**base,"timestamp":"2026-01-01T00:00:05Z"}, fault)
    events=db.anomalies()
    assert list(events.status)==["RECOVERY","ANOMALY","ANOMALY"]

def test_sensor_fault_state_persists_without_measurement_event_flood(tmp_path):
    db=HistoryManager(tmp_path/"faults.sqlite")
    key="sensor_fault_state:hardware:ph"
    assert db.get_setting(key,"ONLINE")=="ONLINE"
    db.save_setting(key,"SIGNAL_INVALID")
    for _ in range(5):
        assert db.get_setting(key)=="SIGNAL_INVALID"
    assert db.get_setting(key)=="SIGNAL_INVALID"
