# Smart Attendance: Face + RFID (ESP32 + Osmo Pocket 3)

A two-factor attendance and building-entry system. A student taps an RFID card, and a camera confirms that the face in front of it belongs to the card's owner. The result is logged as attendance and announced with a buzzer.

- **Something you have:** the RFID card says *who claims to be here*.
- **Something you are:** the face confirms *it is really them*.

Because the card already names the person, the system only compares the live face with **one** stored face (1:1 verification). That is faster and more accurate than searching every enrolled student, and a borrowed card on its own isn't enough to get in.

---

## The whole logic in one diagram

```mermaid
flowchart TD
    %% ---------- ESP32 ----------
    subgraph ESP["ESP32 edge node (MicroPython, powered by a power bank)"]
        BOOT["Power on: connect to Wi-Fi, play 3-note boot chirp"] --> WAIT["Poll the RC522 reader every 100 ms"]
        WAIT -->|no card| WAIT
        WAIT -->|card detected| DEB{"Same card within the last 3 s?"}
        DEB -->|yes, ignore| WAIT
        DEB -->|no| TICK["Short tick: card read"]
        TICK --> NET{"Wi-Fi connected?"}
        NET -->|no| ERR["Error beep: high-low-high"]
        NET -->|yes| POST["Send card UID to laptop: POST /scan"]
    end

    %% ---------- Laptop ----------
    subgraph SRV["Laptop server (Python, FastAPI)"]
        POST --> LOOK{"Card UID enrolled in the database?"}
        LOOK -->|no| UNK["Result: unknown. Remember UID as 'last unknown card'"]
        LOOK -->|yes| BUSY{"Scanner free?"}
        BUSY -->|no| BSY["Result: busy"]
        BUSY -->|yes| VER["Show 'Name: look at the camera'. Grab Osmo frames for up to 6 s"]
        VER --> FACE["Each frame: find largest face, convert to 128 numbers, measure distance to stored face"]
        FACE --> HIT{"2 frames with distance under 0.50?"}
        HIT -->|yes| OK["Result: granted. Show 'Welcome Name'"]
        HIT -->|time up, no face ever found| NOF["Result: denied. Show 'No face seen'"]
        HIT -->|time up, faces did not match| BAD["Result: denied. Show 'Face does not match'"]
        UNK --> LOG[("SQLite: logs table")]
        OK --> LOG
        NOF --> LOG
        BAD --> LOG
    end

    CAM["Osmo Pocket 3 in USB webcam mode"] -.frames.-> VER

    %% ---------- Feedback ----------
    LOG --> REPLY["JSON reply to ESP32"]
    BSY --> REPLY
    REPLY --> BEEP{"ESP32 plays result"}
    BEEP -->|granted| B1["Rising chirp"]
    BEEP -->|denied| B2["3 low beeps"]
    BEEP -->|unknown| B3["1 long low beep"]
    BEEP -->|busy or error| ERR
    B1 --> WAIT
    B2 --> WAIT
    B3 --> WAIT
    ERR --> WAIT

    %% ---------- Dashboard ----------
    subgraph DASH["Streamlit dashboard"]
        LIVE["Live: camera stream with overlay, recent scans"]
        ATT["Attendance: first 'granted' per student per day, Present or Absent, CSV export"]
        ENR["Enroll: use last unknown card, ID, name, consent"]
        STU["Students: list and delete"]
    end
    LOG --> LIVE
    LOG --> ATT
    UNK -.last unknown UID.-> ENR
    ENR --> CAP["Capture up to 10 face samples in 20 s, average them"]
    CAM -.frames.-> CAP
    CAP --> DB[("SQLite: students table, 128 numbers per student, no photos")]
    DB --> LOOK
    STU --> DB
```

---

## Hardware and what each part does

| Part | Role |
|---|---|
| **RC522 RFID reader + tags** | Reads the card's unique ID over SPI. Runs on 3.3 V only. |
| **ESP32 DevKit** | Edge node running MicroPython. Reads the card, talks to the laptop over Wi-Fi, drives the buzzer. |
| **ESP32 expansion board** | Breaks out the pins and takes power from a power bank, so the ESP32 needs no laptop cable. |
| **Passive buzzer** | Audio feedback. Passive means it needs a PWM tone, which lets each result have its own sound. |
| **DJI Osmo Pocket 3** | Camera, used as a standard USB webcam (UVC) plugged into the laptop. |
| **Laptop** | Does all the heavy work: face recognition, database, API and dashboard. |

**Why the laptop does the vision:** the ESP32 has neither the processing power for face recognition nor the USB-host support to read a webcam. So the system is split in two: a small, cheap edge node at the door, and the laptop as the "brain".

### Wiring
| RC522 | ESP32 |  | Buzzer | ESP32 |
|---|---|---|---|---|
| SDA/SS | GPIO 5 |  | I/O | GPIO 25 |
| SCK | GPIO 18 |  | VCC | 3V3 |
| MOSI | GPIO 23 |  | GND | GND |
| MISO | GPIO 19 | | | |
| RST | GPIO 22 | | | |
| 3.3V | 3V3 | | | |
| GND | GND | | | |

### Sounds
| Sound | Meaning |
|---|---|
| 3-note chirp | ESP32 has started |
| tick | card read |
| rising chirp | **granted**: face matches the card |
| 3 low beeps | **denied**: face doesn't match, or no face seen |
| 1 long low beep | **unknown card**: not enrolled |
| high-low-high | error: no Wi-Fi, server unreachable, or scanner busy |

---

## How a scan works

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

## How enrollment works

1. **Get the card ID:** tap the new card. It beeps "unknown", and the server remembers its ID. On the dashboard, *Use last tapped card* fills it in, so card numbers are never typed by hand.
2. **Fill in the form:** student ID, name, and a consent tick box. All four are required.
3. **Capture the face:** the server collects face samples, 0.2 s apart so slight head movements give different angles, for up to 20 seconds.
   - 10 samples: done.
   - 5 to 9 by the deadline: still accepted.
   - Fewer than 5: enrollment fails with a message about lighting or framing, and nothing is saved.
4. **Average:** the samples are averaged into a single set of 128 numbers, which is more stable than any single frame.
5. **Save:** the record is stored by student ID, so enrolling the same ID again replaces the old face. A card can belong to only one student; if it was assigned to someone else, that older record is removed.

## How face data is stored

- **No photos are saved.** Camera frames exist only in memory while they're being processed.
- Each student is stored as **128 numbers** (a face embedding, about 1 KB) in the `students` table of a local SQLite file, alongside their ID, name and card ID.
- The `logs` table holds time, card, name, result and match score. It contains no face data.
- Deleting a student removes their face data completely. Their past attendance rows are kept.

**Privacy and security notes:**
- The 128 numbers can't easily be turned back into a picture. They are still biometric data, though, because they can identify a person.
- The database file isn't encrypted.
- The live camera stream can be viewed by anyone on the same network.
- Students give consent at enrollment.

## Software components

| File | What it does |
|---|---|
| `firmware/Smart Attendence.py` | Everything on the ESP32 in one file: settings, RC522 driver, Wi-Fi, buzzer, main loop. Saved on the board as `main.py`. |
| `server/api.py` | The FastAPI server: `/scan`, `/enroll`, `/logs`, `/attendance`, `/students`, and the live `/video` stream with overlays. |
| `server/face_engine.py` | Face detection, the 128-number conversion, 1:1 verification, and enrollment averaging (`face_recognition` / dlib). |
| `server/camera.py` | Reads the Osmo continuously in the background, and reconnects by itself if the camera sleeps or is unplugged. |
| `server/db.py` | SQLite storage: the `students` and `logs` tables, plus the attendance query. |
| `server/dashboard.py` | Streamlit dashboard: Live, Attendance, Enroll and Students tabs. |
| `server/config.py` | Tunable settings: camera, match threshold (0.50), time allowed for a face check (6 s), number of enrollment samples (10). |

## Limitations and future work

- **No liveness check:** a good photo held up to the camera could pass. A blink check (MediaPipe Face Mesh) would fix this.
- **Duplicates aren't detected:** the same face can be enrolled under two IDs.
- **Lighting matters most:** dim or side lighting causes "no face seen" denials.
- **Laptop address:** the ESP32 is set to one laptop address. A fixed address on the router, or automatic discovery, would make it sturdier.
- **Ideas:**
  - An OLED on the ESP32 to show the student's name.
  - A face-only mode (search everyone, no card) for building entry.
  - MQTT instead of HTTP when there are many door units.
# IoT-Group3-Final-Project
