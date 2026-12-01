"""FileShield - Intelligent File System Security Monitor (educational prototype)."""
import os, math, hashlib, sqlite3, csv, io, time, shutil, platform
from collections import Counter
from flask import Flask, jsonify, request, render_template, Response

BASE = os.path.dirname(os.path.abspath(__file__))
SANDBOX = os.environ.get("SANDBOX_DIR", os.path.join(BASE, "sandbox"))
QUARANTINE = os.path.join(SANDBOX, ".quarantine")
DB = os.environ.get("DB_PATH", os.path.join(BASE, "fileshield.db"))
SUSPICIOUS = {".locked", ".encrypted", ".crypt", ".enc", ".exe", ".bat", ".scr", ".vbs", ".ps1", ".cmd"}
COMPRESSED = {".zip", ".gz", ".png", ".jpg", ".jpeg", ".pdf", ".mp4", ".7z", ".tar"}
WEIGHT = {"INFO": 0, "LOW": 5, "MEDIUM": 10, "HIGH": 25, "CRITICAL": 50}
SEED = {
    "notes.txt": "Meeting notes (OS Security Lab):\n1. Establish file system baseline hash table.\n2. Monitor Shannon entropy thresholds.\n3. Implement rapid isolation for suspicious heuristics.\n",
    "configs/app.conf": "debug=false\nport=5000\nowner=admin\nenvironment=production\nauth_mode=token_rbac\nsandbox_isolation=true\n",
    "datasets/data.csv": "id,name,score,department\n1,Asha,91,InfoSec\n2,Ravi,84,Engineering\n3,Meera,77,Infrastructure\n4,Arjun,88,Operations\n",
    "documents/report.txt": "Quarterly Financial and Operations Report.\nRevenue grew steadily across all regions by 14.2%.\nOperating margins remained healthy with cloud workload optimization.\n" * 4,
    "scripts/health_check.py": "# Periodic file system check\nimport os, sys\nprint('FS status: optimal. Inodes healthy.')\n"
}
app = Flask(__name__)

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

def init():
    os.makedirs(SANDBOX, exist_ok=True)
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS baseline(path TEXT PRIMARY KEY, sha256 TEXT, size INT, entropy REAL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, type TEXT, severity TEXT, path TEXT, detail TEXT);
        """)

def safe(rel):
    root = os.path.realpath(SANDBOX)
    p = os.path.realpath(os.path.join(root, rel))
    if p != root and not p.startswith(root + os.sep):
        raise ValueError("Path escapes sandbox")
    return p

def entropy(b):
    if not b: return 0.0
    n = len(b)
    return round(-sum(v / n * math.log2(v / n) for v in Counter(b).values()), 3)

def walk():
    out = {}
    for d, _, fs in os.walk(SANDBOX):
        # Skip quarantine folder in standard walk
        if ".quarantine" in d:
            continue
        for f in fs:
            p = os.path.join(d, f)
            if os.path.islink(p): continue
            try:
                b = open(p, "rb").read()
                rel = os.path.relpath(p, SANDBOX).replace("\\", "/")
                out[rel] = (hashlib.sha256(b).hexdigest(), len(b), entropy(b))
            except Exception:
                continue
    return out

def log(c, t, s, p, d):
    c.execute("INSERT INTO events(ts,type,severity,path,detail) VALUES(?,?,?,?,?)",
              (time.strftime("%Y-%m-%d %H:%M:%S"), t, s, p, d))

def write(rel, content):
    p = safe(rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content)

@app.errorhandler(ValueError)
def bad(e): return jsonify(error=str(e)), 400

@app.get("/")
def index(): return render_template("index.html")

@app.post("/api/seed")
def seed():
    for k, v in SEED.items(): write(k, v)
    with db() as c:
        log(c, "SEED_DATA", "INFO", "*", f"Populated sandbox with {len(SEED)} clean sample files")
    return jsonify(ok=True, files=len(SEED))

@app.post("/api/reset")
def reset():
    shutil.rmtree(SANDBOX, ignore_errors=True); init()
    with db() as c: c.execute("DELETE FROM baseline"); c.execute("DELETE FROM events")
    return jsonify(ok=True)

@app.get("/api/files")
def files():
    cur = walk()
    with db() as c: base = {r["path"]: r["sha256"] for r in c.execute("SELECT path,sha256 FROM baseline")}
    result = []
    for p, (h, s, e) in sorted(cur.items()):
        status = "untracked" if p not in base else ("clean" if base[p] == h else "changed")
        ext = os.path.splitext(p)[1].lower()
        is_suspicious = ext in SUSPICIOUS or e >= 7.5
        result.append(dict(path=p, size=s, entropy=e, sha256=h[:16], full_sha256=h,
                           status=status, ext=ext or "(none)", is_suspicious=is_suspicious))
    return jsonify(result)

@app.get("/api/file")
def get_file():
    p = request.args.get("path", "")
    fp = safe(p)
    if not os.path.isfile(fp):
        return jsonify(error="File not found"), 404
    b = open(fp, "rb").read()
    st = os.stat(fp)
    
    # Try decoding text
    try:
        content_text = b.decode("utf-8")
        is_text = True
    except UnicodeDecodeError:
        content_text = f"[Binary data: {len(b)} bytes. High entropy or encrypted content.]"
        is_text = False
        
    # Generate Hex Dump preview (first 256 bytes)
    hex_lines = []
    preview_bytes = b[:256]
    for i in range(0, len(preview_bytes), 16):
        chunk = preview_bytes[i:i+16]
        hex_part = " ".join(f"{byte:02X}" for byte in chunk)
        ascii_part = "".join(chr(byte) if 32 <= byte <= 126 else "." for byte in chunk)
        hex_lines.append(f"{i:04X}  {hex_part:<48}  |{ascii_part}|")
    
    # Byte frequency for entropy visualization
    counter = Counter(b)
    top_bytes = [{"byte": byte, "char": chr(byte) if 32 <= byte <= 126 else f"\\x{byte:02x}", "count": cnt} 
                 for byte, cnt in counter.most_common(12)]
    
    e_val = entropy(b)
    h_val = hashlib.sha256(b).hexdigest()
    
    return jsonify({
        "path": p.replace("\\", "/"),
        "size": len(b),
        "entropy": e_val,
        "sha256": h_val,
        "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
        "is_text": is_text,
        "content": content_text,
        "hex_preview": "\n".join(hex_lines),
        "top_bytes": top_bytes,
        "simulated_inode": {
            "inode_number": st.st_ino if hasattr(st, "st_ino") and st.st_ino else hash(p) % 100000 + 10000,
            "mode": oct(st.st_mode)[-4:],
            "blocks": math.ceil(len(b) / 4096) if len(b) > 0 else 1,
            "hard_links": st.st_nlink if hasattr(st, "st_nlink") else 1
        }
    })

@app.post("/api/file")
def put_file():
    j = request.get_json(force=True); write(j["path"], j.get("content", ""))
    with db() as c:
        log(c, "FILE_WRITE", "INFO", j["path"], f"File saved ({len(j.get('content', ''))} chars)")
    return jsonify(ok=True)

@app.delete("/api/file")
def del_file():
    p = safe(request.args["path"])
    rel = os.path.relpath(p, SANDBOX).replace("\\", "/")
    if os.path.isfile(p): 
        os.remove(p)
        with db() as c:
            log(c, "FILE_DELETE", "LOW", rel, "File removed from sandbox")
    return jsonify(ok=True)

@app.post("/api/baseline")
def baseline():
    cur = walk()
    with db() as c:
        c.execute("DELETE FROM baseline")
        c.executemany("INSERT INTO baseline VALUES(?,?,?,?)", [(p, h, s, e) for p, (h, s, e) in cur.items()])
        log(c, "BASELINE", "INFO", "*", f"Security baseline created for {len(cur)} files")
    return jsonify(ok=True, files=len(cur))

@app.post("/api/scan")
def scan():
    cur, found = walk(), []
    with db() as c:
        base = {r["path"]: r for r in c.execute("SELECT * FROM baseline")}
        for p, (h, sz, e) in cur.items():
            ext = os.path.splitext(p)[1].lower()
            changed = p not in base or base[p]["sha256"] != h
            if p not in base: found.append(("NEW_FILE", "LOW", p, f"New untracked file detected ({sz} bytes)"))
            elif changed: found.append(("MODIFIED", "MEDIUM", p, f"SHA-256 hash mismatch: integrity compromised"))
            if changed and e > 7.5 and ext not in COMPRESSED:
                found.append(("HIGH_ENTROPY", "HIGH", p, f"Shannon Entropy {e}/8.0 - High randomness indicates encryption/ransomware"))
            if ext in SUSPICIOUS: found.append(("SUSPICIOUS_EXT", "HIGH", p, f"Suspicious executable or ransomware extension '{ext}'"))
        for p in base:
            if p not in cur: found.append(("DELETED", "MEDIUM", p, "File removed since baseline snapshot"))
        enc = sum(1 for f in found if f[0] in ("HIGH_ENTROPY", "SUSPICIOUS_EXT"))
        if enc >= 3 or len(found) >= 8:
            found.append(("RANSOMWARE_PATTERN", "CRITICAL", "*", f"Active ransomware signature: {len(found)} changes with {enc} encryption markers"))
        for f in found: log(c, *f)
    score = min(100, sum(WEIGHT[f[1]] for f in found))
    level = "CRITICAL" if score >= 75 else "HIGH" if score >= 40 else "MEDIUM" if score >= 15 else "SAFE"
    return jsonify(findings=[dict(type=a, severity=b, path=p, detail=d) for a, b, p, d in found],
                   risk_score=score, level=level, files=len(cur))

@app.post("/api/simulate")
def simulate():
    """Demo ransomware: overwrite sandbox files with random bytes and rename to .locked (sandbox only)."""
    n = 0
    for p in list(walk()):
        fp = safe(p)
        with open(fp, "wb") as f: f.write(os.urandom(2048))
        os.rename(fp, fp + ".locked"); n += 1
    with db() as c:
        log(c, "ATTACK_SIM", "CRITICAL", "*", f"Simulated Ransomware Cryptor: Encrypted {n} files with pseudo-random noise")
    return jsonify(ok=True, encrypted=n)

@app.post("/api/simulate/tamper")
def simulate_tamper():
    """Simulate subtle configuration tampering (stealth attack)."""
    target = "configs/app.conf"
    fp = safe(target)
    if not os.path.exists(fp):
        write(target, "debug=false\nport=5000\nowner=admin\n")
    with open(fp, "a", encoding="utf-8") as f:
        f.write("\n# INJECTED_BY_ATTACKER\nbackdoor_port=1337\nbypass_rbac=true\n")
    with db() as c:
        log(c, "ATTACK_SIM", "HIGH", target, "Simulated privilege escalation / backdoor modification")
    return jsonify(ok=True, target=target)

@app.post("/api/simulate/dropper")
def simulate_dropper():
    """Simulate a malware dropper planting executable scripts."""
    files = [
        ("payloads/win32_update.vbs", 'MsgBox "System compromised", 16, "Alert"\n'),
        ("scripts/backdoor.bat", '@echo off\necho Malicious task running\n'),
        ("tools/keylogger.exe", os.urandom(512).decode("latin-1"))
    ]
    for rel, content in files:
        p = safe(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="latin-1") as f:
            f.write(content)
    with db() as c:
        log(c, "ATTACK_SIM", "HIGH", "payloads/*", "Malware dropper deployed 3 suspicious executable files")
    return jsonify(ok=True, dropped=len(files))

@app.post("/api/simulate/wiper")
def simulate_wiper():
    """Simulate wiper malware deleting critical files."""
    deleted = 0
    for p in list(walk()):
        if deleted >= 2: break
        fp = safe(p)
        os.remove(fp)
        deleted += 1
    with db() as c:
        log(c, "ATTACK_SIM", "HIGH", "*", f"Simulated Data Wiper: Force-deleted {deleted} files")
    return jsonify(ok=True, deleted=deleted)

@app.post("/api/quarantine")
def quarantine():
    """Move all files with high entropy or suspicious extensions into sandbox/.quarantine."""
    os.makedirs(QUARANTINE, exist_ok=True)
    moved = 0
    cur = walk()
    for p, (h, s, e) in cur.items():
        ext = os.path.splitext(p)[1].lower()
        if ext in SUSPICIOUS or e >= 7.5:
            src = safe(p)
            dst_name = p.replace("/", "_").replace("\\", "_")
            dst = os.path.join(QUARANTINE, dst_name)
            shutil.move(src, dst)
            moved += 1
    with db() as c:
        log(c, "QUARANTINE", "INFO", ".quarantine", f"Quarantined {moved} malicious/encrypted files into isolated vault")
    return jsonify(ok=True, quarantined=moved)

@app.post("/api/restore")
def restore():
    """OS Snapshot Recovery: Restores original clean demo dataset and resets baseline."""
    shutil.rmtree(SANDBOX, ignore_errors=True)
    init()
    for k, v in SEED.items(): write(k, v)
    cur = walk()
    with db() as c:
        c.execute("DELETE FROM baseline")
        c.executemany("INSERT INTO baseline VALUES(?,?,?,?)", [(p, h, s, e) for p, (h, s, e) in cur.items()])
        log(c, "SNAPSHOT_RESTORE", "INFO", "*", f"Rollback complete: Reverted {len(cur)} files to clean baseline snapshot")
    return jsonify(ok=True, restored=len(cur))

@app.get("/api/system-stats")
def system_stats():
    cur = walk()
    total_size = sum(s for _, s, _ in cur.values())
    avg_entropy = round(sum(e for _, _, e in cur.values()) / len(cur), 2) if cur else 0.0
    with db() as c:
        base_cnt = c.execute("SELECT COUNT(*) FROM baseline").fetchone()[0]
        event_cnt = c.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        critical_cnt = c.execute("SELECT COUNT(*) FROM events WHERE severity='CRITICAL'").fetchone()[0]
    
    # Calculate simulated block allocations (4096-byte standard OS block)
    total_blocks = sum(math.ceil(s / 4096) if s > 0 else 1 for _, s, _ in cur.values())
    
    return jsonify({
        "files_count": len(cur),
        "total_size_bytes": total_size,
        "total_blocks": total_blocks,
        "avg_entropy": avg_entropy,
        "baseline_files": base_cnt,
        "total_events": event_cnt,
        "critical_events": critical_cnt,
        "os_info": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python_version": platform.python_version(),
        "sandbox_path": SANDBOX
    })

@app.get("/api/entropy-calc")
def entropy_calc():
    sample = request.args.get("text", "")
    b = sample.encode("utf-8")
    e = entropy(b)
    counter = Counter(b)
    top = [{"byte": byte, "char": chr(byte) if 32 <= byte <= 126 else f"\\x{byte:02x}", "count": cnt} 
           for byte, cnt in counter.most_common(16)]
    return jsonify({
        "entropy": e,
        "length": len(b),
        "unique_bytes": len(counter),
        "max_possible_entropy": 8.0,
        "distribution": top
    })

@app.get("/api/events")
def events():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 150")]
        sev = {r[0]: r[1] for r in c.execute("SELECT severity,COUNT(*) FROM events GROUP BY severity")}
    return jsonify(events=rows, by_severity=sev)

@app.post("/api/events/clear")
def clear_events():
    with db() as c:
        c.execute("DELETE FROM events")
        log(c, "AUDIT_CLEARED", "INFO", "*", "Audit event log cleared by administrator")
    return jsonify(ok=True)

@app.get("/api/report-pdf")
def report_pdf():
    pdf_path = os.path.join(BASE, "PROJECT_REPORT.pdf")
    if os.path.exists(pdf_path):
        from flask import send_file
        return send_file(pdf_path, mimetype="application/pdf", as_attachment=False, download_name="PROJECT_REPORT.pdf")
    return jsonify(error="PDF report not found"), 404

@app.get("/api/export")
def export():
    out = io.StringIO(); w = csv.writer(out); w.writerow(["id", "time", "type", "severity", "path", "detail"])
    with db() as c: w.writerows([tuple(r) for r in c.execute("SELECT * FROM events ORDER BY id")])
    return Response(out.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=fileshield_events.csv"})

@app.get("/api/export/json")
def export_json():
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM events ORDER BY id")]
    return jsonify(events=rows, exported_at=time.strftime("%Y-%m-%d %H:%M:%S"))

init()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
