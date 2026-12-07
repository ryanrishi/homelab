import json, os, subprocess, sys

ROOT = sys.argv[1]
plan = json.load(open(sys.argv[2]))
DRY = plan.get("dry_run", False)
files = plan["files"] if DRY else [f for f in plan["files"] if f["batch"] == plan["batch"]]
KIND = {"video": "video", "audio": "audio", "subtitle": "subtitles"}


def identify(path):
    j = json.loads(subprocess.run(["mkvmerge", "-J", path], capture_output=True, text=True, check=True).stdout)
    return j["tracks"], j["container"]["properties"]["duration"]


leftover = [f["rel"] for f in plan["files"] if os.path.exists(os.path.join(ROOT, f["rel"] + ".orig"))]
if leftover and not DRY:
    sys.exit(f"previous batch not cleaned up: {leftover}")

failed = 0
for f in files:
    src = os.path.join(ROOT, f["rel"])
    tracks, dur = identify(src)
    if len(tracks) != f["ntracks"]:
        print(f"skip {f['rel']}: {len(tracks)} tracks, plan expects {f['ntracks']}", flush=True)
        continue
    langs = [t["id"] for t in tracks if (t["properties"].get("language") or "und") != f["langs"][str(t["id"])]]
    if langs:
        print(f"warn {f['rel']}: language differs on track ids {langs}", flush=True)
    mismatch = [t["id"] for t in tracks if KIND[f["types"][str(t["id"])]] != t["type"]]
    if mismatch:
        print(f"FAIL {f['rel']}: track ids {mismatch} differ from the plan", flush=True)
        failed += 1
        continue
    if DRY:
        print(f"ok {f['rel']}", flush=True)
        continue
    keep = set(f["keep"])
    a = [str(t["id"]) for t in tracks if t["type"] == "audio" and t["id"] in keep]
    s = [str(t["id"]) for t in tracks if t["type"] == "subtitles" and t["id"] in keep]
    part = src + ".part"
    cmd = ["mkvmerge", "-q", "-o", part]
    cmd += ["--audio-tracks", ",".join(a)] if a else ["-A"]
    cmd += ["--subtitle-tracks", ",".join(s)] if s else ["-S"]
    r = subprocess.run(cmd + [src], capture_output=True, text=True)
    if r.returncode not in (0, 1):
        print(f"FAIL {f['rel']}: mkvmerge {r.returncode} {r.stdout[-300:]}", flush=True)
        failed += 1
        if os.path.exists(part): os.remove(part)
        continue
    out, odur = identify(part)
    want = len([t for t in tracks if t["id"] in keep])
    if len(out) != want or abs(odur - dur) > 1e9:
        print(f"FAIL {f['rel']}: {len(out)} tracks (want {want}), duration {dur} -> {odur}", flush=True)
        failed += 1
        os.remove(part)
        continue
    os.rename(src, src + ".orig")
    os.rename(part, src)
    print(f"done {f['rel']}: {len(tracks)} -> {len(out)} tracks, "
          f"{os.path.getsize(src + '.orig') / 1e9:.1f} -> {os.path.getsize(src) / 1e9:.1f} GB", flush=True)
print(f"batch {plan['batch']} complete, {failed} failed", flush=True)
sys.exit(1 if failed else 0)
