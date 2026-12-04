# Smart Attendance: Face + RFID

A two-factor attendance and building-entry system. A student taps an RFID card, and a camera confirms that the face in front of it belongs to the card's owner. The result is logged as attendance and announced with a buzzer.

- **Something you have:** the RFID card says *who claims to be here*.
- **Something you are:** the face confirms *it is really them*.

Because the card already names the person, the system only compares the live face with **one** stored face (1:1 verification). That is faster and more accurate than searching every enrolled student, and a borrowed card on its own isn't enough to get in.

**Contents:** [Group members](#group-members-and-contributions) · [Hardware and software](#hardware-and-software) · [Wiring](#wiring) · [Setup](#setup) · [Run](#run) · [Test](#test) · [How it works](#how-it-works) · [Known problems](#known-problems-and-limitations) · [References](#references)

## Group members and contributions

IoT Group 

| Member | Contribution |
|---|---|
| [Bin Mara] | [Coding] |
| [Meach Monika] | [Making slide and presentation] |
| [Moeng Monymatin] | [Making slide] |

## Hardware and software

| Hardware | Role |
|---|---|
| ESP32 DevKit (30-pin) | Controller. Reads cards, sends requests over Wi-Fi, drives the buzzer. |
| ESP32 expansion board | Breaks out the pins and takes power from a power bank. |
| RC522 RFID reader and tags | Sensor. Reads the card ID over SPI. |
| Passive buzzer module | Plays a different sound for each result, using PWM. |
| DJI Osmo Pocket 3 | Camera, used as a USB webcam. Any webcam that works with OpenCV should do. |
| Laptop | Runs face recognition, the database and the dashboard. |
| Power bank, USB cables, jumper wires | Power and connections. |

The ESP32 can't run this face recognition or read a USB webcam, so the laptop does that work.

| Software | Used for |
|---|---|
| MicroPython and Thonny | ESP32 firmware and code upload |
| Python 3 (tested on 3.14, Linux) | Laptop server |
| FastAPI and Uvicorn | API that the ESP32 calls |
| OpenCV | Camera input and video overlay |
| face_recognition / dlib | Face detection and matching |
| SQLite | Students and attendance log |
| Streamlit, pandas, Requests | Dashboard |

## Wiring

> **The RC522 runs on 3.3 V only.** 5 V can damage it.

| RC522 pin | ESP32 pin |
|---|---|
| SDA / SS | GPIO 5 |
| SCK | GPIO 18 |
| MOSI | GPIO 23 |
| MISO | GPIO 19 |
| RST | GPIO 22 |
| 3.3V | 3V3 |
| GND | GND |
| IRQ | Not connected |

| Buzzer pin | ESP32 pin |
|---|---|
| I/O | GPIO 25 |
| VCC | 3V3 |
| GND | GND |

## Setup

These commands are for Ubuntu or Debian Linux.

### 1. Laptop: get the code and libraries
```bash
sudo apt install git cmake build-essential python3-venv python3-dev
git clone https://github.com/mrrmara1100/IoT-Group3-Final-Project.git
cd IoT-Group3-Final-Project/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```
dlib compiles from source, so the last step can take about 10 minutes.

### 2. Laptop: network
Connect the laptop and the ESP32 to the same network. The ESP32 needs **2.4 GHz** Wi-Fi. Find the laptop's address, and open the port if the `ufw` firewall is on:
```bash
hostname -I
sudo ufw allow 8000
```

### 3. Camera
Plug in the Osmo Pocket 3 by USB-C and choose **Webcam** on its screen. From `server/`, find its number and preview it (press `q` to close):
```bash
.venv/bin/python camera.py --list
.venv/bin/python camera.py --show 2
```
The default is camera `2`. To use another, change `CAMERA_INDEX` in `server/config.py`.

### 4. ESP32: upload the code
1. Connect the ESP32 by USB and open Thonny (`sudo apt install thonny`). If the port is refused on Linux, run `sudo usermod -aG dialout $USER`, then log out and back in.
2. Install MicroPython: *Tools → Options → Interpreter → MicroPython (ESP32) → Install or update MicroPython*.
3. Open `firmware/Smart Attendence.py` and set these lines:
   ```python
   WIFI_SSID = "YOUR_WIFI_NAME"
   WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"
   SERVER_URL = "http://<laptop address>:8000"
   ```
4. Save it on the ESP32 as **`main.py`**: *File → Save as… → MicroPython device*. If the board already has a `main.py` you need, rename that one first.
5. Restart the board. It should play a 3-note chirp.

**Don't commit your real Wi-Fi password.** Save your edited copy outside this repository, or with a name ending in `.local.py`, which Git ignores.

## Run

Use two terminals, both in the `server` folder.

```bash
# Terminal 1: API server
.venv/bin/uvicorn api:app --host 0.0.0.0 --port 8000
```
```bash
# Terminal 2: dashboard
.venv/bin/streamlit run dashboard.py --server.headless true
```

1. Open http://localhost:8501. The **Live** tab should show the camera.
2. Power the ESP32 from the power bank and wait for the 3-note chirp.
3. Run `hostname -I` again. If the address changed, update `SERVER_URL` on the ESP32.

Press `Ctrl+C` in each terminal to stop. Records stay in `server/attendance.db`.

## Test

| # | Do this | Expected result |
|---|---|---|
| 1 | Tap a card that isn't enrolled | 1 long beep, logged as `unknown` |
| 2 | **Enroll** tab: *Use last tapped card*, enter ID and name, tick consent, click **Enroll**, face the camera | "Enrolled" message |
| 3 | Tap that card while its owner faces the camera | Rising chirp, logged as `granted` |
| 4 | Have someone else tap that card | 3 low beeps, logged as `denied` |
| 5 | Tap it with nobody in view | 3 low beeps, "No face seen" on the Live tab |
| 6 | Open the **Attendance** tab | Owner is Present; CSV downloads |

**Without the ESP32:** use *Test without the ESP32* on the **Live** tab.

### Sounds
| Sound | Meaning |
|---|---|
| 3-note chirp | ESP32 has started |
| tick | card read |
| rising chirp | **granted**: face matches the card |
| 3 low beeps | **denied**: face doesn't match, or no face seen |
| 1 long low beep | **unknown card**: not enrolled |
| high-low-high | error: no Wi-Fi, server unreachable, or scanner busy |

### Results so far
24 taps logged from 27 November to 1 December 2026. A lower distance is a closer match, and the limit is 0.50.

| Result | Taps | Detail |
|---|---|---|
| Granted | 5 | Distance 0.22 to 0.497 |
| Denied | 1 | Distance 0.576 |
| Denied | 4 | No face found |
| Unknown | 14 | Card not enrolled at the time |

This is a small functional test, not a full accuracy study.

## How it works

![System diagram: the ESP32 reads a card, the laptop checks the face and logs the result, and the ESP32 plays a sound. Enrollment is shown below.](docs/system_diagram.svg)

### A scan
1. **Card read:** the ESP32 checks the reader 10 times per second. If the same card was handled in the last 3 seconds, it's ignored. This stops one tap from being counted many times.
2. **Request:** the ESP32 sends the card ID to the laptop over Wi-Fi and waits up to 15 seconds for an answer.
3. **Lookup:** the server looks up the card. If no student owns it, the answer is **unknown**, and the card ID is remembered so it can be enrolled straight away.
4. **Face check:** the server shows "*Name*: look at the camera" on the live picture, then checks Osmo frames for up to 6 seconds.
   - Each frame is shrunk to 640 pixels wide for speed.
   - The largest face is used, so people in the background are ignored.
   - That face is turned into 128 numbers and compared with the stored ones.
5. **Decision:**
   - **Granted** as soon as 2 frames are close enough (distance under 0.50). Requiring 2 frames prevents a single lucky frame from letting someone in.
   - **Denied** if time runs out. The screen says *No face seen* or *Face does not match*, so the student knows whether to retry or not.
6. **Record and reply:** every result is saved in the log with time, card, name, result and match score. The ESP32 then plays the matching sound.
7. **One at a time:** only one face check or enrollment runs at once. A tap during a check gets a "busy" reply.

### Enrollment
1. **Get the card ID:** tap the new card. It beeps "unknown", and the server remembers its ID. On the dashboard, *Use last tapped card* fills it in, so card numbers are never typed by hand.
2. **Fill in the form:** student ID, name, and a consent tick box. All are required, including the card ID.
3. **Capture the face:** the server collects face samples, 0.2 s apart so slight head movements give different angles, for up to 20 seconds.
   - 10 samples: done.
   - 5 to 9 by the deadline: still accepted.
   - Fewer than 5: enrollment fails with a message about lighting or framing, and nothing is saved.
4. **Average:** the samples are averaged into a single set of 128 numbers, which is more stable than any single frame.
5. **Save:** the record is stored by student ID, so enrolling the same ID again replaces the old face. A card can belong to only one student; if it was assigned to someone else, that older record is removed.

### Face data and privacy
- **No photos are saved.** Camera frames exist only in memory while they're being processed.
- Each student is stored as **128 numbers** (a face embedding, about 1 KB) in the `students` table of a local SQLite file, alongside their ID, name and card ID.
- The `logs` table holds time, card, name, result and match score. It contains no face data.
- Deleting a student removes their face data completely. Their past attendance rows are kept.

**Privacy and security notes:**
- The 128 numbers can't easily be turned back into a picture. They are still biometric data, though, because they can identify a person.
- The database file isn't encrypted.
- The live camera stream can be viewed by anyone on the same network.
- Students give consent at enrollment.

### Project files
| File | What it does |
|---|---|
| `firmware/Smart Attendence.py` | Everything on the ESP32 in one file: settings, RC522 driver, Wi-Fi, buzzer, main loop. Saved on the board as `main.py`. |
| `server/api.py` | The FastAPI server: `/scan`, `/enroll`, `/logs`, `/attendance`, `/students`, and the live `/video` stream with overlays. |
| `server/face_engine.py` | Face detection, the 128-number conversion, 1:1 verification, and enrollment averaging (`face_recognition` / dlib). |
| `server/camera.py` | Reads the Osmo continuously in the background, and reconnects by itself if the camera sleeps or is unplugged. |
| `server/db.py` | SQLite storage: the `students` and `logs` tables, plus the attendance query. |
| `server/dashboard.py` | Streamlit dashboard: Live, Attendance, Enroll and Students tabs. |
| `server/config.py` | Tunable settings: camera, match threshold (0.50), time allowed for a face check (6 s), number of enrollment samples (10). |
| `server/requirements.txt` | Python libraries for the laptop. |
| `docs/system_diagram.svg` | The system diagram shown above. |
| `docs/Smart_Attendance_Presentation.pptx` | Presentation slides. |
| `HOW_TO_RUN.md` | Extra notes for our own laptop and ESP32. |

## Known problems and limitations

| Problem | What to do |
|---|---|
| No sound at power-on | Check that our code is saved on the ESP32 as `main.py`, and check the buzzer wiring. |
| Error beep (high-low-high) on every tap | Check that the server is running, the firewall allows port 8000, and `SERVER_URL` matches `hostname -I`. |
| ESP32 can't join Wi-Fi | Use 2.4 GHz. On an iPhone hotspot, turn on *Maximize Compatibility*. |
| "No face seen" | Face the camera and put a light in front of you. |
| "Face does not match" for the right person | Enroll again in the same lighting. |
| Dashboard can't reach the API | Start Uvicorn with `--host 0.0.0.0`. |
| Dashboard waits at `Email:` | Press Enter, or start it with `--server.headless true`. |

- **No liveness check:** a photo of the owner could pass. A blink check is a possible fix.
- **No login on the API:** anyone on the same network can view the stream, read logs, or enroll and delete students. Use a trusted network.
- **Card IDs can be copied:** the card isn't secure on its own. The face check is the second factor.
- **Duplicate faces aren't detected:** one face can be enrolled under two IDs.
- **Fixed laptop address:** the ESP32 must be updated when the address changes.
- **One check at a time:** the system has one camera and handles one person at once.
- **The database isn't encrypted.**

**Possible improvements:** liveness check, login, automatic server discovery, encrypted storage, and a screen at the door.

## References

- [MicroPython for ESP32: quick reference](https://docs.micropython.org/en/latest/esp32/quickref.html)
- [micropython-mfrc522](https://github.com/wendlers/micropython-mfrc522), the basis for our RC522 driver
- [face_recognition](https://github.com/ageitgey/face_recognition)
- [dlib](http://dlib.net/)
- [FastAPI](https://fastapi.tiangolo.com/)
- [OpenCV](https://docs.opencv.org/)
- [Streamlit](https://docs.streamlit.io/)
- [Thonny](https://thonny.org/)
