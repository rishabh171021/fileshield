# FileShield OS – Intelligent File System Security & Forensics Monitor
### Operating Systems College Project

**Project Team:**
- **Prince Singh** — Roll No: `2401730054`
- **Himanshi** — Roll No: `2401730027`

**Detailed Project Report:** See [PROJECT_REPORT.md](file:///c:/Users/swast/Downloads/fileshield/PROJECT_REPORT.md) for full phase-by-phase documentation matching the 100-mark rubric.

---

### Quick Execution Steps:
1. **Run locally:** `uv run --with flask python app.py` (or `pip install -r requirements.txt && python app.py`)
2. **Open browser:** Go to `http://localhost:5000`
3. **Execute unit tests:** `uv run --with pytest --with flask pytest -q`

---

### Viva / Demonstration Sequence:
1. **Load demo files** (`/api/seed`)
2. **Create baseline snapshot** (`/api/baseline`)
3. **Run integrity scan** (`/api/scan`) → Status: **SAFE**
4. **Edit a file** in the FS Explorer tab or trigger **Tamper / Dropper** attack
5. **Simulate ransomware** (`/api/simulate`) → High entropy detected! Status: **CRITICAL**
6. **Remediation:** Click **Quarantine** or **Rollback to Snapshot** to restore filesystem.
