import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT, OUT = sys.argv[1], sys.argv[2]
SKIP = ("featurette", "extras", "sample", "behind the scenes", "deleted scenes", "trailer")
LANGS = {"eng", "en", "und", ""}
IMAGE = {"hdmv_pgs_subtitle", "dvd_subtitle"}
POINTS = (0.05, 0.25, 0.5, 0.75, 0.95)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path, *args):
    return json.loads(run(["ffprobe", "-v", "error", "-of", "json", *args, path]).stdout or "{}")


def files():
    for d, _, names in os.walk(ROOT):
        if any(s in d.lower() for s in SKIP):
            continue
        for n in names:
            p = os.path.join(d, n)
            if n.lower().endswith((".mkv", ".mp4", ".m4v", ".avi")) and os.path.getsize(p) > float(os.environ.get("MIN_BYTES", "500e6")):
                yield p


def track(out, s):
    mks = f"{out}/s{s['index']}.mks"
    pk = probe(mks, "-show_entries", "packet=pts_time,duration_time,size").get("packets", [])
    ev = [(float(p["pts_time"]), float(p.get("duration_time") or 0), int(p.get("size") or 0))
          for p in pk if p.get("pts_time") not in (None, "N/A")]
    with open(f"{out}/s{s['index']}.events.json", "w") as f:
        json.dump(ev, f)
    if s["codec_name"] in IMAGE:
        shown = [e for e in ev if e[2] > 100]
        for i, q in enumerate(POINTS):
            if not shown:
                break
            t = shown[min(int(q * len(shown)), len(shown) - 1)][0]
            run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1920x1080:r=4:d=5",
                 "-ss", f"{max(t - 2, 0):.3f}", "-i", mks, "-filter_complex",
                 "[0:v][1:s]overlay=(W-w)/2:(H-h)/2,scale=960:-2", "-ss", f"{min(t, 2) + 0.5:.3f}",
                 "-frames:v", "1", f"{out}/s{s['index']}.f{i}.jpg"])
    else:
        run(["ffmpeg", "-v", "error", "-y", "-i", mks, "-f", "srt", f"{out}/s{s['index']}.srt"])
    os.remove(mks)


def scan(path):
    rel = os.path.relpath(path, ROOT)
    out = os.path.join(OUT, rel.replace("/", "__"))
    if os.path.exists(f"{out}/done"):
        return
    os.makedirs(out, exist_ok=True)
    meta = probe(path, "-show_streams", "-show_format")
    with open(f"{out}/probe.json", "w") as f:
        json.dump(meta, f)
    subs = [s for s in meta.get("streams", []) if s["codec_type"] == "subtitle"
            and s.get("tags", {}).get("language", "").lower() in LANGS]
    if subs:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", path]
        for s in subs:
            cmd += ["-map", f"0:{s['index']}", "-c", "copy", "-f", "matroska", f"{out}/s{s['index']}.mks"]
        r = run(cmd)
        if r.returncode:
            open(f"{out}/error.txt", "w").write(r.stderr)
        for s in subs:
            if os.path.exists(f"{out}/s{s['index']}.mks"):
                track(out, s)
    open(f"{out}/done", "w").write(rel)
    print(f"done {rel} ({len(subs)} tracks)", flush=True)


todo = sorted(files())
print(f"{len(todo)} files", flush=True)
with ThreadPoolExecutor(int(os.environ.get("JOBS", "2"))) as ex:
    list(ex.map(scan, todo))
print("scan complete", flush=True)
