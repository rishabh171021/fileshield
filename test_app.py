import os, tempfile
d = tempfile.mkdtemp()
os.environ["SANDBOX_DIR"] = d + "/sb"; os.environ["DB_PATH"] = d + "/t.db"
import app as a
c = a.app.test_client()

def setup():
    c.post("/api/reset"); c.post("/api/seed"); c.post("/api/baseline")

def test_clean_scan():
    setup(); r = c.post("/api/scan").get_json()
    assert r["findings"] == [] and r["level"] == "SAFE"

def test_modification_detected():
    setup(); c.post("/api/file", json={"path": "notes.txt", "content": "tampered"})
    types = [f["type"] for f in c.post("/api/scan").get_json()["findings"]]
    assert "MODIFIED" in types

def test_deleted_and_new():
    setup(); c.delete("/api/file?path=notes.txt"); c.post("/api/file", json={"path": "x.txt", "content": "hi"})
    types = [f["type"] for f in c.post("/api/scan").get_json()["findings"]]
    assert "DELETED" in types and "NEW_FILE" in types

def test_ransomware_pattern():
    setup(); c.post("/api/simulate"); r = c.post("/api/scan").get_json()
    assert "RANSOMWARE_PATTERN" in [f["type"] for f in r["findings"]] and r["level"] == "CRITICAL"

def test_path_traversal_blocked():
    assert c.post("/api/file", json={"path": "../../evil.txt", "content": "x"}).status_code == 400

def test_entropy():
    assert a.entropy(b"aaaa") == 0.0 and a.entropy(os.urandom(4096)) > 7.5
