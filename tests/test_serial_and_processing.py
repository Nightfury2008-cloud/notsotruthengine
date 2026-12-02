import json
import pandas as pd
import pytest
import sys
import types
from app.core.data_processing import validate_measurement, normalize_csv
from app.core.serial_manager import SerialManager

def sample():
    return {"type":"measurement","schema_version":1,"seq":1,
            "ph":{"raw_adc":100,"voltage_v":0.08,"value":None,"valid":False,"calibrated":False},
            "ec":{"raw_adc":100,"voltage_v":0.08,"value":None,"valid":False,"calibrated":False},
            "temperature_c":None,"temperature_valid":False}

def test_valid_json_schema_and_invalid():
    assert validate_measurement(json.loads(json.dumps(sample())))==sample()
    with pytest.raises(ValueError): validate_measurement({"type":"other"})

def test_csv_mapping_and_missing_values():
    frame=pd.DataFrame({"time":["2026-01-01T00:00:00Z"],"pH_value":[7],"conductivity":[None],"temp":[25]})
    normalized=normalize_csv(frame,{"timestamp":"time","ph":"pH_value","ec":"conductivity","temperature":"temp"})
    assert pd.isna(normalized.ec.iloc[0])

def test_serial_worker_rejects_bad_and_duplicate_messages(monkeypatch):
    manager=SerialManager()
    valid=sample()
    class FakePort:
        def __init__(self,*args,**kwargs):
            self.reset_called = False
            self.lines=[b"\r\n",b"ets Jul 29 2019 12:21:46\r\n",b"not-json\n",b"not-json\n",b'{"type":"measurement"}\n',
                (json.dumps(valid)+"\n").encode(),(json.dumps(valid)+"\n").encode()]
        def reset_input_buffer(self): self.reset_called = True
        def readline(self):
            if self.lines: return self.lines.pop(0)
            manager._stop.set(); return b""
        def close(self): pass
    monkeypatch.setitem(sys.modules,"serial",types.SimpleNamespace(Serial=FakePort))
    manager._worker("fake",115200)
    assert manager.drain()==[valid]
    assert manager.stats["malformed_messages"] == 3
    events=[]
    while not manager.events.empty(): events.append(manager.events.get_nowait())
    assert sum("rejected_message" in event for event in events) == 2
    assert any("duplicate_or_stale_sequence" in event for event in events)

def test_sampling_command_is_bounded_and_versioned():
    manager=SerialManager()
    manager.set_sampling_interval(1500)
    command=json.loads(manager.commands.get_nowait())
    assert command=={"type":"command","schema_version":1,"command":"set_sampling_interval","interval_ms":1500}
    with pytest.raises(ValueError): manager.set_sampling_interval(100)

def test_rescan_onewire_command_is_versioned():
    manager=SerialManager()
    manager.rescan_onewire()
    command=json.loads(manager.commands.get_nowait())
    assert command=={"type":"command","schema_version":1,"command":"rescan_onewire"}
