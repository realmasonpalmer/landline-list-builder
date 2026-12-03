"""Local web UI: settings, run presets, download CSVs, self-update from git."""
import os, subprocess, sys, threading, webbrowser
from flask import Flask, jsonify, request, send_from_directory, Response
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out")
ENV = os.path.join(ROOT, ".env")
KEYS = ["APOLLO_API_KEY", "MAPS_API_URL", "MAPS_API_KEY", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"]
PORT = int(os.environ.get("LLB_PORT", 8765))
app = Flask(__name__)
job = {"proc": None, "log": []}


def read_env():
    d = {}
    if os.path.exists(ENV):
        for line in open(ENV):
            if "=" in line and not line.startswith("#"):
                k, v = line.rstrip("\n").split("=", 1); d[k] = v
    return d


@app.get("/")
def index():
    return send_from_directory(os.path.dirname(__file__), "index.html")


@app.get("/api/state")
def state():
    env = read_env()
    presets = [k for k in yaml.safe_load(open(os.path.join(ROOT, "presets.yaml"))) if not k.startswith("_")]
    files = sorted(os.listdir(OUT)) if os.path.isdir(OUT) else []
    files = [f for f in files if f.endswith(".csv")]
    running = job["proc"] is not None and job["proc"].poll() is None
    ver = subprocess.run(["git", "log", "-1", "--format=%h %cd", "--date=short"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    try:
        blocked = sorted(yaml.safe_load(open(os.path.join(ROOT, "presets.yaml"))).get("_blocked_states") or [])
    except Exception:
        blocked = []
    configured = bool(env.get("APOLLO_API_KEY") and env.get("MAPS_API_KEY"))
    return jsonify(blocked_states=blocked, configured=configured, presets=presets, files=files, running=running, log=job["log"][-300:], version=ver,
                   settings={k: ("set" if env.get(k) else "") for k in KEYS},
                   maps_url=env.get("MAPS_API_URL", ""))


@app.post("/api/settings")
def save_settings():
    env = read_env()
    for k, v in request.json.items():
        if k in KEYS and v.strip():
            env[k] = v.strip()
    with open(ENV, "w") as f:
        f.writelines(f"{k}={v}\n" for k, v in env.items())
    os.chmod(ENV, 0o600)
    return jsonify(ok=True)


def _pump(proc):
    for line in proc.stdout:
        job["log"].append(line.rstrip())
    job["log"].append(f"— finished (exit {proc.wait()})")


@app.post("/api/test/<svc>")
def test(svc):
    """Free connection checks (no credits used)."""
    import requests
    env = {**read_env(), **{k: v for k, v in (request.json or {}).items() if v}}
    try:
        if svc == "apollo":
            r = requests.get("https://api.apollo.io/v1/auth/health",
                             headers={"X-Api-Key": env.get("APOLLO_API_KEY", "")}, timeout=20)
            ok = r.ok and r.json().get("is_logged_in", r.ok)
        elif svc == "twilio":
            sid = env.get("TWILIO_ACCOUNT_SID", "")
            r = requests.get(f"https://api.twilio.com/2010-04-01/Accounts/{sid}.json",
                             auth=(sid, env.get("TWILIO_AUTH_TOKEN", "")), timeout=20)
            ok = r.ok
        else:
            return jsonify(ok=False, msg="No free test for this service")
        return jsonify(ok=bool(ok), msg="Connected" if ok else f"Rejected (HTTP {r.status_code})")
    except Exception as e:
        return jsonify(ok=False, msg=str(e))


@app.post("/api/run")
def run():
    if job["proc"] and job["proc"].poll() is None:
        return jsonify(error="A run is already in progress"), 409
    form = request.form
    cmd = [sys.executable, "-u", "-m", "src.build", "--preset", form["preset"],
           "--max-pages", form.get("max_pages", "5")]
    cmd += ["--maps-pages", form.get("maps_pages", "10")]
    if form.get("gap_fill"): cmd.append("--gap-fill")
    if form.get("target", "").strip() not in ("", "0"): cmd += ["--target", form["target"].strip()]
    if form.get("gap_limit", "").strip() not in ("", "0"): cmd += ["--gap-limit", form["gap_limit"].strip()]
    if form.get("contacts"): cmd.append("--contacts")
    if form.get("emails"): cmd.append("--emails")
    if form.get("landline_only"): cmd.append("--landline-only")
    if form.get("include_voip"): cmd.append("--include-voip")
    if form.get("dry_run"): cmd.append("--dry-run")
    up = request.files.get("exclude")
    if up and up.filename:
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, "_exclude_upload.tmp"); up.save(path); cmd += ["--exclude", path]
    job["log"] = ["$ " + " ".join(cmd[3:])]
    job["proc"] = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=_pump, args=(job["proc"],), daemon=True).start()
    return jsonify(ok=True)


@app.post("/api/stop")
def stop():
    if job["proc"] and job["proc"].poll() is None:
        job["proc"].terminate()
    return jsonify(ok=True)


@app.get("/download/<name>")
def download(name):
    return send_from_directory(OUT, name, as_attachment=True)


@app.post("/api/update")
def update():
    out = []
    for cmd in (["git", "pull", "--ff-only"],
                [sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"]):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        out.append(r.stdout + r.stderr)
        if r.returncode:
            return jsonify(ok=False, output="\n".join(out))
    # Restart this server with the new code after the response is sent.
    threading.Timer(1.0, lambda: os.execv(sys.executable, [sys.executable, "-m", "app.server", "--no-browser"])).start()
    return jsonify(ok=True, output="\n".join(out))


@app.post("/api/open-folder")
def open_folder():
    os.makedirs(OUT, exist_ok=True)
    subprocess.Popen(["open", OUT])
    return jsonify(ok=True)


@app.post("/api/quit")
def quit_app():
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return jsonify(ok=True)


if __name__ == "__main__":
    os.chdir(ROOT)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    app.run(host="127.0.0.1", port=PORT)
