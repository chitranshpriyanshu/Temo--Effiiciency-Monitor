# Stress Detector System

A Python-based stress monitoring system with a Windows agent and Flask admin dashboard.

## Features

- Collects keyboard and mouse behavior signals from client systems.
- Extracts features such as typing speed, error rate, pause ratio, key interval variance, mouse movement variance, and click rate.
- Classifies hourly activity into Focus, Stress, or Fatigue.
- Shows connected systems, current state, productivity score, hourly logs, heatmaps, and analytics charts.
- Supports admin login, agent token validation, SQLite storage, and email alerts for repeated stress patterns.
- Includes PyInstaller build scripts for admin and agent executables.

## Tech Stack

- Python
- Flask
- SQLite
- pynput
- Chart.js
- PyInstaller

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run Admin Dashboard

```bash
python admin_main.py
```

Open:

```text
http://127.0.0.1:5000
```

Default credentials:

```text
Username: admin
Password: admin123
```

Set production credentials with environment variables:

```text
SDS_ADMIN_USERNAME
SDS_ADMIN_PASSWORD
SDS_SECRET_KEY
SDS_AGENT_TOKEN
```

## Run Agent

Copy `agent_config.json.example` to `agent_config.json`, update the server URL, then run:

```bash
python main.py
```

## Build Executables

```bash
build_admin.bat
build_agent.bat
```

Generated files are written to `build/` and `dist/`, which are ignored by Git.
