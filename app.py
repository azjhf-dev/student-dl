import hmac, os, re, subprocess, threading, time, ipaddress, socket
from urllib.parse import urlparse
from flask import Flask, request, Response, abort, render_template_string

app = Flask(__name__)
PASSCODE = os.environ.get("APP_PASSCODE", "").strip()
MAX_PARALLEL = int(os.environ.get("MAX_PARALLEL", "1"))
FMT = os.environ.get("YTDLP_FORMAT", "best[ext=mp4][height<=720]/best[height<=720]/best")
sem = threading.Semaphore(MAX_PARALLEL)
fails = {}  # ip -> (count, first_ts)

PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Video downloader</title>
<style>body{font:16px system-ui;max-width:520px;margin:2rem auto;padding:0 1rem}
input,button{font:inherit;padding:.7rem;width:100%;box-sizing:border-box;margin:.3rem 0}
button{background:#1a73e8;color:#fff;border:0;border-radius:6px}.m{color:#b00}.s{color:#666;font-size:.85rem}</style>
<h2>Get a video</h2>
<form method=post action=/dl>
<input name=url placeholder="Paste video link (https://...)" required inputmode=url>
<input name=code type=password placeholder="Class passcode" required>
<button>Download</button></form>
{% if msg %}<p class=m>{{msg}}</p>{% endif %}
<p class=s>The file goes straight to your device. Nothing is stored on the server. Only for videos you may download.</p>"""

def client_ip():
    return (request.headers.get("X-Forwarded-For", request.remote_addr) or "?").split(",")[0].strip()

def locked(ip):
    c, t = fails.get(ip, (0, 0))
    if time.time() - t > 900:
        fails.pop(ip, None); return False
    return c >= 5

def safe_url(u):
    p = urlparse(u)
    if p.scheme != "https" or not p.hostname or len(u) > 500:
        return False
    try:
        for ai in socket.getaddrinfo(p.hostname, 443):
            ip = ipaddress.ip_address(ai[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except Exception:
        return False
    return True

@app.get("/")
def index():
    return render_template_string(PAGE, msg=request.args.get("m"))

@app.get("/healthz")
def health():
    return "ok"

@app.post("/dl")
def dl():
    ip = client_ip()
    if locked(ip):
        return render_template_string(PAGE, msg="Too many wrong passcodes. Try again in 15 minutes."), 429
    if not PASSCODE or not hmac.compare_digest(request.form.get("code", "").strip(), PASSCODE):
        c, t = fails.get(ip, (0, time.time())); fails[ip] = (c + 1, t)
        return render_template_string(PAGE, msg="Wrong passcode. (Any length works; check for typos.)"), 403
    url = request.form.get("url", "").strip()
    if not safe_url(url):
        return render_template_string(PAGE, msg="Use a public https video link."), 400
    if not sem.acquire(blocking=False):
        return render_template_string(PAGE, msg="Server is busy with another download. Try again in a minute."), 503
    base = ["yt-dlp", "--no-playlist", "--no-warnings", "--max-filesize", "700M", "-f", FMT]
    try:
        meta = subprocess.run(base + ["--print", "%(title)s.%(ext)s", "--skip-download", url],
                              capture_output=True, text=True, timeout=60)
        if meta.returncode != 0 or not meta.stdout.strip():
            sem.release()
            err = (meta.stderr or "").strip().splitlines()[-1:] or ["Could not read that link."]
            return render_template_string(PAGE, msg=err[0][:200]), 502
        name = re.sub(r'[^\w.\- ]+', '_', meta.stdout.strip().splitlines()[0])[:120] or "video.mp4"
        proc = subprocess.Popen(base + ["-o", "-", url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except Exception as e:
        sem.release()
        return render_template_string(PAGE, msg="Failed: %s" % str(e)[:100]), 500

    def gen():
        try:
            while True:
                b = proc.stdout.read(65536)
                if not b: break
                yield b
        finally:
            proc.kill(); proc.wait(); sem.release()
    return Response(gen(), mimetype="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name, "Cache-Control": "no-store"})
