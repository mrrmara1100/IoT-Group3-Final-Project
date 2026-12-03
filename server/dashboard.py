"""Streamlit dashboard.  Run:  streamlit run dashboard.py"""
import os
from datetime import date

import pandas as pd
import requests
import streamlit as st

API = os.environ.get("API_URL", "http://localhost:8000")
st.set_page_config(page_title="Face Attendance", layout="wide")
st.title("Face + RFID Attendance")


def api(method, path, **kw):
    try:
        r = requests.request(method, API + path, timeout=kw.pop("timeout", 5), **kw)
        if r.status_code >= 400:
            st.error(f"{r.status_code}: {r.json().get('detail', r.text)}")
            return None
        return r.json()
    except requests.RequestException as e:
        st.error(f"API not reachable at {API} ({e}). Is `uvicorn api:app` running?")
        return None


live, attend, enroll, people = st.tabs(["Live", "Attendance", "Enroll", "Students"])

# ---------------- Live ----------------
with live:
    left, right = st.columns([3, 2])
    left.markdown(f'<img src="{API}/video" style="width:100%;border-radius:8px">',
                  unsafe_allow_html=True)

    @st.fragment(run_every=2)
    def live_log():
        rows = api("GET", "/logs?limit=15") or []
        if rows:
            df = pd.DataFrame(rows)[["ts", "name", "uid", "result", "distance", "device"]]
            st.dataframe(df, hide_index=True, use_container_width=True)
        else:
            st.info("No scans yet.")

    with right:
        st.subheader("Recent scans")
        live_log()
        with st.expander("Test without the ESP32"):
            test_uid = st.text_input("Card UID", key="test_uid")
            if st.button("Simulate tap") and test_uid:
                with st.spinner("Verifying..."):
                    st.write(api("POST", "/scan", json={"uid": test_uid, "device": "dashboard"},
                                 timeout=20))

# ---------------- Attendance ----------------
with attend:
    day = st.date_input("Day", date.today())
    present = pd.DataFrame(api("GET", f"/attendance?day={day.isoformat()}") or [],
                           columns=["student_id", "name", "first_seen"])
    roster = pd.DataFrame(api("GET", "/students") or [],
                          columns=["student_id", "name", "uid", "created_at"])
    table = roster[["student_id", "name"]].merge(present[["student_id", "first_seen"]],
                                                 on="student_id", how="left")
    table["status"] = table["first_seen"].apply(lambda v: "Present" if pd.notna(v) else "Absent")
    c1, c2 = st.columns(2)
    c1.metric("Present", int((table.status == "Present").sum()))
    c2.metric("Absent", int((table.status == "Absent").sum()))
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.download_button("Download CSV", table.to_csv(index=False),
                       file_name=f"attendance_{day.isoformat()}.csv", mime="text/csv")

# ---------------- Enroll ----------------
with enroll:
    st.write("1. Tap the new card on the reader (it will beep *unknown*). "
             "2. Click **Use last tapped card**. 3. Fill in details and stand in front of the camera.")
    if st.button("Use last tapped card"):
        last = api("GET", "/last_unknown") or {}
        if last.get("uid"):
            st.session_state.enroll_uid = last["uid"]
        else:
            st.warning("No unknown card tapped yet.")
    with st.form("enroll_form"):
        sid = st.text_input("Student ID")
        name = st.text_input("Name")
        uid = st.text_input("Card UID", key="enroll_uid")
        consent = st.checkbox("Student consents to storing a face embedding (no photo is saved)")
        if st.form_submit_button("Enroll"):
            if not (sid and name and uid and consent):
                st.warning("Fill all fields and tick consent.")
            else:
                with st.spinner("Look at the camera and turn your head slightly..."):
                    if api("POST", "/enroll", json={"student_id": sid, "name": name, "uid": uid},
                           timeout=40):
                        st.success(f"Enrolled {name}")

# ---------------- Students ----------------
with people:
    for s in api("GET", "/students") or []:
        c1, c2, c3, c4 = st.columns([2, 3, 2, 1])
        c1.write(s["student_id"]); c2.write(s["name"]); c3.code(s["uid"])
        if c4.button("Delete", key="del_" + s["student_id"]):
            api("DELETE", f"/students/{s['student_id']}")
            st.rerun()
