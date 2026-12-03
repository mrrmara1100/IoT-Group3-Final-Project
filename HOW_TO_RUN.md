# How to Run

See `README.md` for how the system works. This file is only about running it.

## Every time you run it

1. **Camera:** plug the Osmo Pocket 3 into the laptop's USB-C port and choose **Webcam** on its screen.
2. **Terminal 1, the API server** (talks to the ESP32 and the camera):
   ```bash
   cd ~/Desktop/face-attendance/server
   .venv/bin/uvicorn api:app --host 0.0.0.0 --port 8000
   ```
3. **Terminal 2, the dashboard:**
   ```bash
   cd ~/Desktop/face-attendance/server
   .venv/bin/streamlit run dashboard.py --server.headless true
   ```
   Then open http://localhost:8501.
4. **Check the laptop's address:** run `hostname -I`. It must match `SERVER_URL` in `main.py` on the ESP32, currently `http://192.168.1.8:8000`. If it changed, see [Changing the server address](#changing-the-server-address).
5. **ESP32:** power it from the power bank. Wait for the 3-note chirp, then tap a card.

Stop the server or dashboard with `Ctrl+C`. Your data lives in `server/attendance.db` and stays between runs.

## One-time setup (already done on this laptop)

- **Python environment:** everything is installed in `server/.venv` (Python 3.14, dlib 20.0.1). You never need to activate it. Just use `.venv/bin/...` as above.
- **Firewall:** port 8000 must be open so the ESP32 can reach the server. Run this once (it needs your password):
  ```bash
  sudo ufw allow 8000
  ```
- **Fixed address (recommended):** in your router's settings, reserve the laptop's current address (192.168.1.8). This is often called "DHCP reservation" or "static lease". It stops the address changing before a demo.

## Camera

The Osmo is camera index **2** on this laptop, which is the default in `server/config.py`. Index 0 is the built-in webcam. If the picture is wrong or black:
```bash
cd ~/Desktop/face-attendance/server
.venv/bin/python camera.py --list      # the Osmo is the one showing 1920x1080
.venv/bin/python camera.py --show 2    # preview, press q to quit
CAMERA_INDEX=3 .venv/bin/uvicorn api:app --host 0.0.0.0 --port 8000   # use a different index
```
If the Osmo is unplugged or falls asleep while the server is running, plug it back in. The server reconnects by itself within a few seconds.

## ESP32 firmware

The program on the ESP32 is `firmware/Smart Attendence.py`, saved on the board as **`main.py`**. Your other program is kept on the board as `old_main.py`.

**First-time install** (already done):
1. Install Thonny: `sudo apt install thonny`. If the serial port is denied, run `sudo usermod -aG dialout $USER`, then log out and back in.
2. In Thonny: *Tools → Options → Interpreter → MicroPython (ESP32) → Install or update MicroPython*.
3. Check the settings at the top of the file: Wi-Fi name, password, and `SERVER_URL`.
4. Open it in Thonny → *File → Save as… → MicroPython device* → name it `main.py`.

### Changing the server address
1. Plug the ESP32 into the laptop with its micro-USB cable. Use a USB-A port, or unplug the Osmo for a minute.
2. In Thonny, open `main.py` from the **MicroPython device**.
3. Change the line to `SERVER_URL = "http://<new address>:8000"`.
4. Save it back to the device as `main.py`, then click **Stop/Restart**.

Also update `firmware/Smart Attendence.py` on the laptop so the two copies match.

### Switching between this program and your other program
In Thonny, click **Stop/Restart** so the Shell shows `>>>`. Then paste one of these lines.

Run your **other** program:
```python
import os; os.rename('main.py', 'Smart Attendence.py'); os.rename('old_main.py', 'main.py')
```
Run **Smart Attendance** again:
```python
import os; os.rename('main.py', 'old_main.py'); os.rename('Smart Attendence.py', 'main.py')
```
Press **Ctrl+D** to restart the board after either one.

### Networking
The ESP32 joins the router's **2.4 GHz** network, because it can't use 5 GHz. The laptop can stay on the 5 GHz network from the same router, since both are on the same home network.

## Demo flow

1. **Enroll:** on the dashboard's **Enroll** tab, tap a new card (you'll hear the long beep), then click *Use last tapped card*. Fill in ID and name, tick consent, click **Enroll**, and look at the camera for about 5 seconds, turning your head slightly.
2. **Granted:** tap the card while facing the camera. You'll hear the rising chirp, and the Live tab shows "Welcome <name>".
3. **Denied:** have someone else tap your card. They should get 3 low beeps.
4. **Unknown:** tap an unenrolled card. You'll hear 1 long beep.
5. **Attendance tab:** today's Present/Absent list, with a CSV download.

To test without the ESP32, use *Test without the ESP32* on the **Live** tab to simulate a tap.

**Before demoing:** put a lamp in front of the student's face and enroll in the same spot and lighting where you'll demo. Re-enrolling with the same student ID replaces the old face.

## Troubleshooting

| Symptom | Likely cause → fix |
|---|---|
| **No sound at all**, not even the boot chirp | The board isn't running the program. Check that `main.py` on the device is Smart Attendance (see above). |
| **Error beep (high-low-high)** on every tap | The server can't be reached. Check that the API server is running, that `http://<laptop address>:8000/logs` opens in a browser, that `hostname -I` matches `SERVER_URL`, and run `sudo ufw allow 8000`. |
| **3 low beeps** and the screen says "No face seen" | No face was found within 6 s. Face the camera directly and add light. |
| **3 low beeps** and "Face does not match" | The face really didn't match, or the lighting is very different from enrollment. Re-enroll in the demo lighting. |
| Enroll fails with "Only got N face samples" | Too dark, or the face is off-centre or turned away. |
| Dashboard page won't load, but the terminal is running | Streamlit is waiting at an `Email:` prompt. Press Enter, or restart it with `--server.headless true`. |
| Black or wrong camera picture | Check the Osmo is in webcam mode, then see [Camera](#camera). |
| See what the ESP32 is doing | Plug it into the laptop, open Thonny and click Stop/Restart. It prints `Wi-Fi OK`, `Card: ...` and `Result: ...`. |

## Tuning (`server/config.py`, restart the API server after changing)

| Setting | Default | Effect |
|---|---|---|
| `MATCH_THRESHOLD` | 0.50 | Lower is stricter: fewer impostors, but more false denials. |
| `VERIFY_TIMEOUT` | 6.0 s | How long to look for a face after a tap. |
| `MATCHES_NEEDED` | 2 | How many matching frames are needed to grant. |
| `ENROLL_SAMPLES` | 10 | How many face samples are averaged at enrollment. |
| `CAMERA_INDEX` | 2 | Which camera is the Osmo. |

## Setting up from scratch on another computer

```bash
sudo apt install cmake build-essential python3-venv
cd ~/Desktop/face-attendance/server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt    # dlib compiles from source, ~10 min
sudo ufw allow 8000
```
Then find the new computer's address with `hostname -I`, update `SERVER_URL` on the ESP32, and find the camera index with `camera.py --list`.
