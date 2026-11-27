# student-dl

Small web page: paste a video link plus the class passcode, and yt-dlp streams the file straight to your browser as a download. Nothing is stored on the server.

- yt-dlp is pinned in requirements.txt (2026.10.21). Bump it when sites break, then redeploy.
- Env vars: APP_PASSCODE (required), MAX_PARALLEL (default 1), YTDLP_FORMAT (default 720p mp4 max).
- Guards: shared passcode, 5 wrong tries per IP locks for 15 min, https only, private IPs blocked, one download at a time, 700 MB cap.
- Run locally: `pip install -r requirements.txt && APP_PASSCODE=x flask --app app run`
- Deploy: Render Docker web service (free tier sleeps after 15 min idle).
- Limit: YouTube often blocks datacenter IPs. If it fails on Render, run it at home or behind a tunnel.
- Use only for videos you own or may download.
