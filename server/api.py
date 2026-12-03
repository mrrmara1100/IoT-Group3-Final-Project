"""FastAPI server: receives RFID scans from the ESP32, verifies faces, logs attendance.

Run:  uvicorn api:app --host 0.0.0.0 --port 8000
"""
import threading
import time
from contextlib import asynccontextmanager
from datetime import date

import cv2
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import config
import db
import face_engine
from camera import Camera

cam: Camera | None = None
busy = threading.Lock()               # one verification / enrollment at a time
overlay = {"text": "Tap your card", "color": (255, 255, 255), "until": 0.0,
           "box": None, "box_ok": False, "box_until": 0.0}
last_unknown = {"uid": None, "ts": None}

GREEN, RED, YELLOW, WHITE = (0, 200, 0), (0, 0, 230), (0, 200, 230), (255, 255, 255)


def show(text, color, seconds=3.0):
    overlay.update(text=text, color=color, until=time.time() + seconds)


def set_box(box, ok):
    overlay.update(box=box, box_ok=ok, box_until=time.time() + 0.6)


@asynccontextmanager
async def lifespan(app):
    global cam
    cam = Camera(config.CAMERA_INDEX, config.CAMERA_WIDTH, config.CAMERA_HEIGHT)
    yield
    cam.stop()


app = FastAPI(title="Face + RFID Attendance", lifespan=lifespan)


class Scan(BaseModel):
    uid: str
    device: str = "door1"


class Enroll(BaseModel):
    student_id: str
    name: str
    uid: str


@app.post("/scan")
def scan(s: Scan):
    uid = s.uid.strip().upper()
    student = db.get_student_by_uid(uid)
    if student is None:
        last_unknown.update(uid=uid, ts=time.strftime("%H:%M:%S"))
        db.add_log(uid, None, None, "unknown", None, s.device)
        show(f"Unknown card {uid}", RED)
        return {"result": "unknown", "uid": uid}

    if not busy.acquire(blocking=False):
        return {"result": "busy"}
    try:
        show(f"{student['name']}: look at the camera", YELLOW, config.VERIFY_TIMEOUT + 1)
        ok, dist = face_engine.verify(cam, student["embedding"], on_box=set_box)
    finally:
        busy.release()

    result = "granted" if ok else "denied"
    db.add_log(uid, student["student_id"], student["name"], result, dist, s.device)
    if ok:
        show(f"Welcome {student['name']}", GREEN)
    elif dist is None:
        show("No face seen - look at the camera and tap again", RED, 4)
    else:
        show(f"Face does not match {student['name']}", RED)
    return {"result": result, "name": student["name"],
            "distance": None if dist is None else round(dist, 3)}


@app.post("/enroll")
def enroll(e: Enroll):
    if not busy.acquire(timeout=10):
        raise HTTPException(409, "Scanner busy, try again")
    try:
        show(f"Enrolling {e.name}: look at camera, turn head slightly", YELLOW, config.ENROLL_TIMEOUT)
        emb = face_engine.enroll(cam, on_box=set_box)
    except RuntimeError as err:
        show("Enrollment failed", RED)
        raise HTTPException(400, str(err))
    finally:
        busy.release()
    db.add_student(e.student_id.strip(), e.name.strip(), e.uid.strip().upper(), emb)
    show(f"Enrolled {e.name}", GREEN)
    return {"ok": True}


@app.get("/last_unknown")
def get_last_unknown():
    return last_unknown


@app.get("/students")
def students():
    return db.list_students()


@app.delete("/students/{student_id}")
def delete_student(student_id: str):
    db.delete_student(student_id)
    return {"ok": True}


@app.get("/logs")
def logs(limit: int = 50):
    return db.get_logs(limit)


@app.get("/attendance")
def attendance(day: str | None = None):
    return db.attendance_on(day or date.today().isoformat())


@app.post("/log")
def device_log(msg: dict):
    """ESP32 can POST debug messages here when it's not plugged into USB."""
    print("[esp32]", msg)
    return {"ok": True}


def _mjpeg():
    while True:
        frame = cam.read() if cam else None
        if frame is None:
            time.sleep(0.1)
            continue
        now = time.time()
        if overlay["box"] and now < overlay["box_until"]:
            t, r, b, l = overlay["box"]
            cv2.rectangle(frame, (l, t), (r, b), GREEN if overlay["box_ok"] else RED, 3)
        text, color = (overlay["text"], overlay["color"]) if now < overlay["until"] \
            else ("Tap your card", WHITE)
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 60), (0, 0, 0), -1)
        cv2.putText(frame, text, (20, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.2, color, 2)
        ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg.tobytes() + b"\r\n"
        time.sleep(1 / 15)


@app.get("/video")
def video():
    return StreamingResponse(_mjpeg(), media_type="multipart/x-mixed-replace; boundary=frame")
