from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from streamlit_autorefresh import st_autorefresh

# Streamlit executes this file with its directory (`app/`) at sys.path[0].
# Import the sibling `core` package directly so the entry file `app.py` cannot
# shadow the top-level package name `app` during `streamlit run app/app.py`.
from core.detection_engine import evaluate
from core.history_manager import HistoryManager
from core.sensor_calibration import fit_linear, apply_temperature_offset
from core.serial_manager import SerialManager, available_ports
from core.simulation import Simulator
from core.csv_manager import load_csv, export_csv

st.set_page_config(page_title="Chemical Truth Engine 2.0", page_icon="⚗️", layout="wide")
st.markdown("""<style>
.stApp {background:#0c1117;color:#e6edf3}.block-container{padding-top:1.4rem;max-width:1500px}
[data-testid="stMetric"]{background:#121b24;border:1px solid #263442;padding:14px;border-radius:8px}
div[data-testid="stAlert"]{border-radius:6px}.cte-sub{color:#9aa9b7;letter-spacing:.12em;font-size:.78rem}
</style>""", unsafe_allow_html=True)

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "chemical_truth.db"
db = HistoryManager(DB_PATH)
if "simulator" not in st.session_state: st.session_state.simulator = Simulator()
if "serial_manager" not in st.session_state: st.session_state.serial_manager = SerialManager()
if "latest" not in st.session_state: st.session_state.latest = None
if "live_buffer" not in st.session_state: st.session_state.live_buffer = []
if "experiment" not in st.session_state:
    stored_experiment = db.active_experiment()
    st.session_state.experiment = ({"name":stored_experiment["name"],"profile":stored_experiment["profile"],
      "expected":stored_experiment["expected"],"tolerances":stored_experiment["tolerances"],
      "description":stored_experiment["description"],"units":stored_experiment["units"]} if stored_experiment else {"name":"Example acid-base experiment", "profile":"Editable example",
      "expected":{"ph":7.0,"ec":1000.0,"temperature":25.0},
      "tolerances":{"ph":0.5,"ec":100.0,"temperature":1.0}, "units":{"ec":"µS/cm"}, "description":"Example only; establish values for your own procedure."})
    st.session_state.experiment_id = stored_experiment["id"] if stored_experiment else None

st.sidebar.markdown("# ⚗ CHEMICAL TRUTH ENGINE")
st.sidebar.caption("2.0 · LET CHEMISTRY VERIFY THE COMPUTER")
page = st.sidebar.radio("Workspace", ["Overview", "Live monitoring", "Calibration", "Experiment setup",
    "Detection analysis", "Simulation mode", "Manual input", "CSV replay", "History", "Settings"])
source = st.sidebar.selectbox("Active data source", ["HARDWARE", "SIMULATION", "MANUAL", "CSV REPLAY"], index=1)
st.sidebar.markdown(f"**SOURCE · {source}**")

def actual_and_flags(record: dict) -> tuple[dict, dict, dict]:
    if record.get("source") == "hardware":
        ph_item, ec_item = record.get("ph") or {}, record.get("ec") or {}
        ph, ec = ph_item.get("value"), ec_item.get("value")
        ph_cal, ec_cal = bool(ph_item.get("calibrated")), bool(ec_item.get("calibrated"))
        # Host-side calibration lets measurements become usable without changing firmware.
        for key, item in (("ph", ph_item), ("ec", ec_item)):
            saved = db.latest_calibration(key)
            if item.get("valid") and not item.get("calibrated") and item.get("voltage_v") is not None and saved:
                coeff = saved["coefficients"]
                if saved["status"] == "verified_by_user" and "slope" in coeff and "intercept" in coeff:
                    converted = float(coeff["slope"]) * float(item["voltage_v"]) + float(coeff["intercept"])
                    if key == "ec":
                        from_unit = coeff.get("unit", "µS/cm")
                        to_unit = st.session_state.experiment.get("units", {}).get("ec", "µS/cm")
                        if from_unit == "mS/cm" and to_unit == "µS/cm": converted *= 1000.0
                        elif from_unit == "µS/cm" and to_unit == "mS/cm": converted /= 1000.0
                    if key == "ph": ph, ph_cal = converted, True
                    else: ec, ec_cal = converted, True
        temp = record.get("temperature_c")
        temp_cal = db.latest_calibration("temperature")
        if record.get("temperature_valid") and temp is not None and temp_cal and temp_cal["status"] == "verified_by_user":
            temp = apply_temperature_offset(float(temp), float(temp_cal["coefficients"].get("offset_c", 0.0)))
        vals = {"ph":ph,"ec":ec,"temperature":temp}
        validity={"ph":bool((record.get("ph") or {}).get("valid")),"ec":bool((record.get("ec") or {}).get("valid")),"temperature":bool(record.get("temperature_valid"))}
        calibrated={"ph":ph_cal,"ec":ec_cal}
        return vals, validity, calibrated
    return ({k:record.get(k) for k in ("ph","ec","temperature")}, record.get("validity",{k:True for k in ("ph","ec","temperature")}), record.get("calibrated",{"ph":True,"ec":True}))

def assess(record: dict):
    vals, valid, calib = actual_and_flags(record)
    result=evaluate(vals,st.session_state.experiment["expected"],st.session_state.experiment["tolerances"],validity=valid,calibration=calib)
    record["detection"]=result.to_dict()
    st.session_state.latest=record
    chart_vals={k:(vals[k] if valid.get(k,False) else None) for k in ("ph","ec","temperature")}
    st.session_state.live_buffer.append({"timestamp":record.get("timestamp"),**chart_vals,"source":record.get("source")})
    st.session_state.live_buffer=st.session_state.live_buffer[-1000:]
    db.save_measurement({**record,**vals,"validity":valid},result.to_dict(),st.session_state.get("experiment_id"))
    return result

def summary_cards():
    rec=st.session_state.latest
    if not rec: st.info("No measurements received yet. Start simulation, enter a manual sample, replay CSV, or connect hardware."); return
    vals, valid, calib=actual_and_flags(rec)
    result=evaluate(vals,st.session_state.experiment["expected"],st.session_state.experiment["tolerances"],validity=valid,calibration=calib)
    labels=[("pH","ph"),("EC · µS/cm","ec"),("Temperature · °C","temperature")]
    cols=st.columns(3)
    for col,(label,key) in zip(cols,labels):
        r=result.parameters[key]
        col.metric(label, "—" if r.actual is None else f"{r.actual:.3f}",
                   delta=(f"residual {r.residual:+.3f}" if r.residual is not None else r.status),
                   delta_color="inverse" if r.status not in ("NORMAL",) else "normal")
        col.caption(f"Expected {r.expected if r.expected is not None else '—'} · tolerance ±{r.tolerance if r.tolerance is not None else '—'} · {r.status}")
    st.write(f"**Overall · {result.overall_status}** — {result.explanation}")

def trend_chart(frame: pd.DataFrame, expected=None):
    if frame.empty: st.info("No data available for chart."); return
    expected = expected or st.session_state.experiment
    fig=make_subplots(rows=3,cols=1,shared_xaxes=True,vertical_spacing=.08,
                      subplot_titles=("pH", "Electrical conductivity · µS/cm", "Temperature · °C"))
    for row,(key,label) in enumerate([("ph","pH"),("ec","EC"),("temperature","Temperature")],start=1):
        if key not in frame: continue
        fig.add_trace(go.Scatter(x=frame["timestamp"],y=frame[key],name=label,mode="lines+markers",connectgaps=False,
                                 line=dict(color="#58a6ff")),row=row,col=1)
        target=expected.get("expected",{}).get(key)
        tolerance=expected.get("tolerances",{}).get(key)
        if target is not None:
            fig.add_hline(y=target,line_dash="dash",line_color="#3fb950",row=row,col=1,
                          annotation_text="expected",annotation_position="top left")
            if tolerance is not None:
                for boundary in (target-float(tolerance),target+float(tolerance)):
                    fig.add_hline(y=boundary,line_dash="dot",line_color="#d29922",opacity=.8,row=row,col=1)
    fig.update_layout(template="plotly_dark",paper_bgcolor="#0c1117",plot_bgcolor="#0c1117",height=650,
                      margin=dict(l=10,r=10,t=35,b=10),legend=dict(orientation="h"))
    st.plotly_chart(fig,use_container_width=True)

def apply_profile_selection() -> None:
    name = st.session_state.get("profile_selector")
    choices = {**st.session_state.get("builtin_profiles", {}), **st.session_state.get("stored_profiles", {})}
    profile = choices.get(name, {})
    expected, tolerances = profile.get("expected", {}), profile.get("tolerances", {})
    for key in ("ph", "ec", "temperature"):
        if expected.get(key) is not None: st.session_state[f"exp_{key}"] = float(expected[key])
        if tolerances.get(key) is not None: st.session_state[f"tol_{key}"] = float(tolerances[key])

st.title("CHEMICAL TRUTH ENGINE 2.0")
st.markdown('<div class="cte-sub">LET CHEMISTRY VERIFY THE COMPUTER</div>', unsafe_allow_html=True)

if page == "Overview":
    st.subheader("Process overview")
    c1,c2,c3=st.columns(3)
    c1.metric("Data source", source); c2.metric("Experiment",st.session_state.experiment["name"])
    c3.metric("Connection", "CONNECTED" if st.session_state.serial_manager.connected else ("SIMULATING" if st.session_state.simulator.running else "STANDBY"))
    summary_cards()
    live_frame=pd.DataFrame(st.session_state.live_buffer)
    trend_chart(live_frame)
    if not live_frame.empty:
        stat_cols=st.columns(4)
        stat_cols[0].metric("Samples in view",len(live_frame))
        for col,key,label in zip(stat_cols[1:],("ph","ec","temperature"),("Mean pH","Mean EC","Mean temperature")):
            values=pd.to_numeric(live_frame[key],errors="coerce").dropna().to_numpy(dtype=float)
            col.metric(label,f"{np.mean(values):.3f}" if values.size else "—")
    st.markdown("#### Recent observed discrepancies")
    anomalies=db.anomalies(10)
    st.dataframe(anomalies,use_container_width=True,hide_index=True) if not anomalies.empty else st.caption("No recorded anomaly events.")
    st.caption("Out-of-tolerance results are process discrepancies and do not prove malicious activity.")

elif page == "Live monitoring":
    st.subheader("Live monitoring")
    st_autorefresh(interval=1000,key="live_monitor_refresh")
    window=st.selectbox("Display window",["1 min","5 min","15 min","60 min"],index=1)
    ports=available_ports(); options=[p[0] for p in ports]
    with st.expander("USB serial connection"):
        chosen=st.selectbox("Serial port",options,format_func=lambda x: next((f"{a} · {b}" for a,b in ports if a==x),x)) if options else None
        b1,b2=st.columns(2)
        if b1.button("Connect",disabled=not chosen): st.session_state.serial_manager.connect(chosen,115200); st.success("Connection worker started.")
        if b2.button("Disconnect"): st.session_state.serial_manager.disconnect(); st.info("Disconnected.")
        st.caption(st.session_state.serial_manager.error or "115200 baud · newline-delimited JSON")
    incoming=st.session_state.serial_manager.drain()
    while not st.session_state.serial_manager.events.empty():
        event=st.session_state.serial_manager.events.get_nowait()
        db.save_device_event(event)
    for msg in incoming:
        msg["source"]="hardware"; msg["timestamp"]=datetime.now(timezone.utc).isoformat(); assess(msg)
    if st.session_state.serial_manager.connected: st.caption("Receiving hardware telemetry.")
    summary_cards()
    frame=pd.DataFrame(st.session_state.live_buffer)
    if not frame.empty:
        minutes=int(window.split()[0]); frame["timestamp"]=pd.to_datetime(frame["timestamp"],errors="coerce",utc=True)
        frame=frame[frame.timestamp >= pd.Timestamp.now(tz="UTC")-pd.Timedelta(minutes=minutes)]
    trend_chart(frame)
    if st.button("Refresh readings"): st.rerun()

elif page == "Calibration":
    st.subheader("Sensor calibration")
    st.warning("Calibration establishes sensor conversion coefficients. It is separate from experiment expected values.")
    ph_tab,ec_tab,temp_tab=st.tabs(["pH", "Electrical conductivity", "Temperature verification"])
    for tab,sensor,unit in [(ph_tab,"ph","pH"),(ec_tab,"ec","µS/cm or mS/cm")]:
        with tab:
            ec_unit = st.selectbox("Conductivity output unit", ["µS/cm", "mS/cm"], key="ec_cal_unit") if sensor == "ec" else None
            st.write(f"Enter reference {unit} and measured module output voltage for each calibration point.")
            points=st.data_editor(pd.DataFrame({"voltage_v":[None,None],f"reference_{sensor}":[None,None]}),num_rows="dynamic",key=f"cal_{sensor}")
            if st.button(f"Fit and save {sensor.upper()} calibration",key=f"save_{sensor}"):
                try:
                    model=fit_linear(zip(points.voltage_v,points[f"reference_{sensor}"]))
                    coefficients = {**model.__dict__}
                    if ec_unit: coefficients["unit"] = ec_unit
                    db.save_calibration(sensor,"linear_voltage",coefficients,"verified_by_user")
                    st.success(f"Saved slope={model.slope:.6g}, intercept={model.intercept:.6g}, R²={model.r_squared:.5f}")
                except Exception as exc: st.error(str(exc))
    with temp_tab:
        rec=st.session_state.latest; measured=(rec or {}).get("temperature_c") if (rec or {}).get("source")=="hardware" else (rec or {}).get("temperature")
        st.metric("Current temperature", "—" if measured is None else f"{measured:.2f} °C")
        reference=st.number_input("Reference thermometer · °C",value=None,placeholder="Enter measured reference")
        if st.button("Record temperature verification") and measured is not None and reference is not None:
            offset=apply_temperature_offset(reference, -float(measured))
            db.save_calibration("temperature","offset_verification",{"measured_c":measured,"reference_c":reference,"offset_c":offset},"verified_by_user")
            st.success(f"Verification recorded; suggested offset {offset:+.3f} °C")
    st.caption("Enter actual measured voltages and values from known standards. No calibration values are prefilled.")
    with db.connect() as con:
        calibration_history=pd.read_sql_query("SELECT sensor,model,coefficients_json,status,created_at FROM sensor_calibrations ORDER BY id DESC LIMIT 100",con)
    st.markdown("#### Saved calibration records")
    st.dataframe(calibration_history,use_container_width=True,hide_index=True) if not calibration_history.empty else st.caption("No calibration records saved.")
    reset_cols=st.columns(3)
    for col,sensor in zip(reset_cols,("ph","ec","temperature")):
        if col.button(f"Reset {sensor.upper()} calibration",key=f"reset_{sensor}"):
            db.save_calibration(sensor,"reset",{},"reset")
            st.warning(f"{sensor.upper()} host calibration reset; firmware constants may also need review.")

elif page == "Experiment setup":
    st.subheader("Expected experimental reference")
    st.info("These are process targets, separate from sensor calibration coefficients. Example profile values are illustrative only.")
    ex=st.session_state.experiment
    stored_profiles=db.profiles()
    builtins={"Acid-base example (illustrative)":{"expected":{"ph":7.,"ec":1000.,"temperature":25.},"tolerances":{"ph":.5,"ec":100.,"temperature":1.}},
              "Neutralization example (illustrative)":{"expected":{"ph":7.,"ec":1000.,"temperature":25.},"tolerances":{"ph":.5,"ec":100.,"temperature":1.}},"Custom":ex}
    profile_options=list(builtins)+list(stored_profiles)
    st.session_state.builtin_profiles, st.session_state.stored_profiles = builtins, stored_profiles
    chosen=st.selectbox("Load process profile",profile_options,index=0,key="profile_selector",on_change=apply_profile_selection)
    loaded=stored_profiles.get(chosen,builtins.get(chosen,ex))
    loaded_expected=loaded.get("expected",ex["expected"]); loaded_tolerances=loaded.get("tolerances",ex["tolerances"])
    name=st.text_input("Experiment name",ex["name"]); profile=chosen
    profile_ec_unit=loaded.get("units",{}).get("ec",ex.get("units",{}).get("ec","µS/cm"))
    ec_unit=st.selectbox("Expected EC unit",["µS/cm","mS/cm"],index=0 if profile_ec_unit=="µS/cm" else 1)
    cols=st.columns(3)
    expected={}; tol={}
    for col,(k,label,default,tdefault) in zip(cols,[("ph","Expected pH",7.,.5),("ec",f"Expected EC · {ec_unit}",1000.,100.),("temperature","Expected temperature · °C",25.,1.)]):
        ref=loaded_expected.get(k); ref=float(default if ref is None else ref)
        allowed=loaded_tolerances.get(k); allowed=float(tdefault if allowed is None else allowed)
        if k == "ph": expected[k]=col.number_input(label,min_value=0.,max_value=14.,value=ref,key=f"exp_{k}")
        elif k == "ec": expected[k]=col.number_input(label,min_value=0.,value=ref,key=f"exp_{k}")
        else: expected[k]=col.number_input(label,min_value=-55.,max_value=125.,value=ref,key=f"exp_{k}")
        tol[k]=col.number_input(f"{label.split(' ·')[0]} tolerance",min_value=0.,value=allowed,key=f"tol_{k}")
    desc=st.text_area("Description / procedure",ex.get("description","")); notes=st.text_area("Notes")
    save_profile=st.checkbox("Save these reference values as a reusable process profile")
    if st.button("Save and activate experiment",type="primary"):
        units={"ec":ec_unit}
        st.session_state.experiment={"name":name,"profile":profile,"expected":expected,"tolerances":tol,"description":desc,"notes":notes,"units":units}
        if save_profile: db.save_profile(profile,{"expected":expected,"tolerances":tol,"description":desc,"units":units})
        with db.connect() as con:
            con.execute("UPDATE experiments SET active=0")
            cur=con.execute("INSERT INTO experiments(name,profile,description,expected_json,tolerances_json,units_json,created_at,active) VALUES(?,?,?,?,?,?,datetime('now'),1)",
                         (name,profile,desc,json.dumps(expected),json.dumps(tol),json.dumps(units)))
            st.session_state.experiment_id=cur.lastrowid
        st.success("Experiment configuration saved and activated.")
    if st.button("Stop active experiment"):
        with db.connect() as con: con.execute("UPDATE experiments SET active=0")
        st.session_state.experiment_id=None
        st.info("Experiment stopped. Measurements from other sources can still be reviewed.")

elif page == "Detection analysis":
    st.subheader("Residual analysis")
    summary_cards()
    rec=st.session_state.latest
    if rec:
        vals,valid,cal=actual_and_flags(rec)
        result=evaluate(vals,st.session_state.experiment["expected"],st.session_state.experiment["tolerances"],validity=valid,calibration=cal)
        st.dataframe(pd.DataFrame([vars(r) for r in result.parameters.values()]),use_container_width=True,hide_index=True)
        st.caption("Residual = calibrated actual measurement − expected experimental value. Deterministic tolerance comparison; no machine learning.")

elif page == "Simulation mode":
    sim=st.session_state.simulator
    st.subheader("Offline simulation")
    st.warning("SIMULATION MODE · Values generated here are labelled simulation and stored separately from hardware records.")
    sim.noise=st.number_input("Relative measurement noise (fraction of expected value)",min_value=0.0,max_value=.2,value=float(sim.noise),step=.001,format="%.3f")
    x,y,z=st.columns(3)
    if x.button("Start / resume"): sim.start() if not sim.running else sim.resume()
    if y.button("Pause"): sim.pause()
    if z.button("Stop"): sim.stop()
    q1,q2,q3,q4=st.columns(4)
    sim.inject_anomaly=q1.checkbox("Inject pH discrepancy",sim.inject_anomaly)
    for key in ("ph","ec","temperature"):
        sim.disconnected.discard(key); sim.invalid.discard(key)
    failure=q2.selectbox("Simulated sensor fault",["None","pH disconnected","EC disconnected","Temperature disconnected","pH invalid","EC invalid","Temperature invalid"])
    if failure!="None":
        key=failure.split()[0].lower(); (sim.disconnected if "disconnected" in failure else sim.invalid).add(key)
    if q3.button("Generate one sample"):
        try: assess(sim.next(st.session_state.experiment["expected"])); st.rerun()
        except RuntimeError as exc: st.error(str(exc))
    if q4.button("Reset simulation"): sim.reset(); st.session_state.live_buffer=[]
    summary_cards()

elif page == "Manual input":
    st.subheader("Manual measurement")
    with st.form("manual"):
        c=st.columns(3); ph=c[0].number_input("pH",0.,14.,7.); ec=c[1].number_input("EC · µS/cm",min_value=0.,value=1000.); temp=c[2].number_input("Temperature · °C",-55.,125.,25.)
        ts=st.text_input("Timestamp (ISO 8601; blank uses current UTC)")
        submitted=st.form_submit_button("Evaluate and save")
    if submitted:
        try:
            if ts:
                parsed=datetime.fromisoformat(ts.strip().replace("Z","+00:00"))
                if parsed.tzinfo is None: parsed=parsed.replace(tzinfo=timezone.utc)
                timestamp=parsed.isoformat()
            else: timestamp=datetime.now(timezone.utc).isoformat()
            result=assess({"timestamp":timestamp,"ph":ph,"ec":ec,"temperature":temp,"validity":{"ph":True,"ec":True,"temperature":True},"calibrated":{"ph":True,"ec":True},"source":"manual"})
            st.success(f"Saved · {result.overall_status}")
        except ValueError as exc: st.error(f"Invalid timestamp: {exc}")
    summary_cards()

elif page == "CSV replay":
    st.subheader("CSV upload and replay")
    uploaded=st.file_uploader("Select measurement CSV",type="csv")
    if uploaded:
        try:
            raw=pd.read_csv(uploaded); st.write("Column mapping")
            mapping={}
            for field in ("timestamp","ph","ec","temperature"):
                guess=next((c for c in raw.columns if c.lower().replace("_c","").startswith(field)),raw.columns[0])
                mapping[field]=st.selectbox(f"{field} column",list(raw.columns),index=list(raw.columns).index(guess),key=f"map_{field}")
            normalized=load_csv(uploaded.getvalue(),mapping)
            st.dataframe(normalized.head(20),use_container_width=True)
            content=uploaded.getvalue()
            if st.session_state.get("csv_content") != content:
                st.session_state.csv_content=content; st.session_state.csv_index=0
                st.session_state.csv_running=False; st.session_state.csv_results=[]
            start,step,pause,stop=st.columns(4)
            if start.button("Start / Resume replay"): st.session_state.csv_running=True
            if step.button("Process next row",disabled=not st.session_state.get("csv_running",False)):
                index=st.session_state.csv_index
                if index < len(normalized):
                    row=normalized.iloc[index]
                    rec={"timestamp":row.timestamp.isoformat() if pd.notna(row.timestamp) else datetime.now(timezone.utc).isoformat(),
                         "ph":row.ph,"ec":row.ec,"temperature":row.temperature,
                         "validity":{k:pd.notna(row[k]) for k in ("ph","ec","temperature")},
                         "calibrated":{"ph":True,"ec":True},"source":"csv_replay"}
                    result=assess(rec); st.session_state.csv_results.append({**rec,"overall_status":result.overall_status})
                    st.session_state.csv_index += 1
                if st.session_state.csv_index >= len(normalized): st.session_state.csv_running=False
            if pause.button("Pause"): st.session_state.csv_running=False
            if stop.button("Stop / reset"):
                st.session_state.csv_running=False; st.session_state.csv_index=0; st.session_state.csv_results=[]
            count=st.session_state.get("csv_index",0)
            st.progress(count/len(normalized) if len(normalized) else 0, text=f"Replay progress · {count}/{len(normalized)}")
            if count==len(normalized) and count: st.success("Replay complete.")
            hist=pd.DataFrame(st.session_state.live_buffer)
            results=pd.DataFrame(st.session_state.get("csv_results",[]))
            st.download_button("Export replay analysis",export_csv(results if not results.empty else hist),"cte_replay_analysis.csv","text/csv")
        except Exception as exc: st.error(str(exc))

elif page == "History":
    st.subheader("Persistent history")
    df=db.measurements(limit=10000)
    if not df.empty:
        sources=["All"]+sorted(df.source.dropna().unique().tolist()); filt=st.selectbox("Source filter",sources)
        if filt!="All": df=df[df.source==filt]
        if "experiment_id" in df and df.experiment_id.notna().any():
            exp_opts={"All":None}
            with db.connect() as con:
                for row in con.execute("SELECT id,name FROM experiments ORDER BY id DESC").fetchall(): exp_opts[f"{row['id']} · {row['name']}"]=row["id"]
            exp_choice=st.selectbox("Experiment filter",list(exp_opts))
            if exp_opts[exp_choice] is not None: df=df[df.experiment_id==exp_opts[exp_choice]]
        q1,q2,q3=st.columns([2,2,1])
        start_day=q1.date_input("From date",value=None); end_day=q2.date_input("Through date",value=None)
        anomalies_only=q3.checkbox("Discrepancies only")
        search=st.text_input("Search measurement / detection JSON")
        if start_day:
            parsed=pd.to_datetime(df.timestamp,errors="coerce",utc=True)
            df=df[parsed.dt.date >= start_day]
        if end_day:
            parsed=pd.to_datetime(df.timestamp,errors="coerce",utc=True)
            df=df[parsed.dt.date <= end_day]
        if anomalies_only and "detection_json" in df:
            df=df[df.detection_json.fillna("").str.contains('"overall_status": "ANOMALY"',regex=False)]
        if search:
            df=df[df.astype(str).apply(lambda row: row.str.contains(search,case=False,regex=False).any(),axis=1)]
        if "timestamp" in df: st.dataframe(df,use_container_width=True,hide_index=True)
        trend_chart(df)
        st.download_button("Export history CSV",export_csv(df),"chemical_truth_history.csv","text/csv")
    else: st.info("No persisted measurements yet.")
    st.subheader("Anomaly and recovery events"); st.dataframe(db.anomalies(500),use_container_width=True,hide_index=True)
    st.subheader("Connection and device events"); st.dataframe(db.device_events(500),use_container_width=True,hide_index=True)

elif page == "Settings":
    st.subheader("Device and application settings")
    st.markdown("#### Hardware pin map")
    st.table(pd.DataFrame([("GPIO34","pH analog OUT (conditioned)","ADC1"),("GPIO35","EC analog OUT (conditioned)","ADC1"),("GPIO18","DS18B20 DATA","1-Wire"),("3V3","DS18B20 VCC","Power"),("GND","Common reference where non-isolated","Ground"),("USB","Computer serial","115200 baud")],columns=["ESP32","Connection","Role"]))
    st.error("pH/EC transmitter models and output ranges are unresolved. Never wire their analog outputs to ESP32 until voltage limits and conditioning are verified.")
    sampling=st.number_input("Sampling interval · ms",min_value=250,max_value=60000,value=1000,step=250)
    retention=st.number_input("History display limit",min_value=100,max_value=100000,value=5000,step=100)
    db.save_setting("sampling_interval_ms",sampling); db.save_setting("history_display_limit",retention)
    if st.button("Apply sampling interval to connected ESP32"):
        try:
            if not st.session_state.serial_manager.connected: st.error("Connect hardware in Live Monitoring first.")
            else:
                st.session_state.serial_manager.set_sampling_interval(int(sampling))
                st.success("Versioned sampling configuration command queued.")
        except Exception as exc: st.error(f"Could not queue configuration: {exc}")
    st.caption("Firmware accepts only the bounded sampling interval command (250–60000 ms); pump or actuator commands are not implemented.")
    st.caption("Pump control is omitted. No driver has been electrically verified or configured.")

