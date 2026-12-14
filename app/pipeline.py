"""Audio file -> kinetic lyric video.  python pipeline.py --audio song.mp3 --config cfg.json

Progress is printed as lines starting with '@@ <percent> <message>' for the GUI.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
NODE_BIN = ROOT / ".tools" / "node_modules" / "node" / "bin"
HF_CLI = ROOT / ".claude" / "skills" / "hyperframes" / "scripts" / "plugin-cli.mjs"
SCAFFOLD = ROOT / "lyric-video"


def say(pct, msg):
    print(f"@@ {pct} {msg}", flush=True)


def run(cmd, cwd=None, env=None, quiet=False):
    p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")
    out = []
    for line in p.stdout:
        out.append(line)
        if not quiet:
            yield line.rstrip()
    p.wait()
    if p.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).name} failed ({p.returncode}):\n" + "".join(out[-15:]))


def do(cmd, **kw):
    for _ in run(cmd, quiet=True, **kw):
        pass


def hf_env():
    env = dict(os.environ)
    env["PATH"] = str(NODE_BIN) + os.pathsep + env.get("PATH", "")
    env["DO_NOT_TRACK"] = "1"
    return env


def hf(args, proj, quiet=True):
    return run([str(NODE_BIN / "node.exe"), str(HF_CLI)] + args, cwd=str(proj), env=hf_env(), quiet=quiet)


def transcribe(audio, out, model_name):
    from faster_whisper import WhisperModel

    cache = Path.home() / ".cache" / "huggingface" / "hub" / f"models--Systran--faster-whisper-{model_name}"
    if cache.exists():
        os.environ["HF_HUB_OFFLINE"] = "1"
    else:
        os.environ.pop("HF_HUB_OFFLINE", None)
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    segs, _ = model.transcribe(str(audio), language="en", word_timestamps=True, vad_filter=False, beam_size=5,
                               condition_on_previous_text=False)
    res = []
    for s in segs:
        res.append(dict(start=s.start, end=s.end, text=s.text.strip(), avg_logprob=s.avg_logprob,
                        words=[dict(text=w.word.strip(), start=round(w.start, 3), end=round(w.end, 3), p=w.probability)
                               for w in (s.words or [])]))
    json.dump(res, open(out, "w", encoding="utf-8"), indent=1)
    return res


def separate(wav_in, wav_out):
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    wav, sr = sf.read(str(wav_in), dtype="float32")
    x = torch.from_numpy(wav.T)[None]
    m = get_model("htdemucs")
    m.eval()
    ref = x.mean(1)
    x = (x - ref.mean()) / ref.std()
    with torch.no_grad():
        out = apply_model(m, x, device="cpu", shifts=0, split=True, overlap=0.25, progress=False)[0]
    out = out * ref.std() + ref.mean()
    sf.write(str(wav_out), out[m.sources.index("vocals")].numpy().T, sr)


def junk(seg):
    """Whisper invents short polite phrases over silence."""
    t = re.sub(r"[^a-z ]", "", seg["text"].lower()).strip()
    return (len(seg["words"]) <= 2 and seg["avg_logprob"] < -0.6) or t in ("thank you", "thanks for watching", "you", "bye")


def merge(mix, voc):
    """Full-mix pass has the better text; add lines only the isolated-vocal pass heard."""
    mix = [s for s in mix if s["words"] and not junk(s)]
    out = list(mix)
    for s in voc or []:
        if not s["words"] or junk(s) or len(s["words"]) > 12:
            continue
        if all(s["end"] < m["start"] - 0.8 or s["start"] > m["end"] + 0.8 for m in mix):
            out.append(s)
    out.sort(key=lambda s: s["start"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    if re.match(r"^https?://", a.audio):
        say(1, "Downloading the audio from the link")
        dl = ROOT / "downloads"
        dl.mkdir(exist_ok=True)
        before = set(dl.glob("*.mp3"))
        do([sys.executable, "-m", "yt_dlp", "-x", "--audio-format", "mp3", "--audio-quality", "0", "--no-playlist",
            "--restrict-filenames", "-o", str(dl / "%(title)s.%(ext)s"), a.audio])
        new = sorted(set(dl.glob("*.mp3")) - before, key=lambda f: f.stat().st_mtime) or \
            sorted(dl.glob("*.mp3"), key=lambda f: f.stat().st_mtime)
        if not new:
            raise RuntimeError("Nothing could be downloaded from that link.")
        audio = new[-1]
        print("downloaded:", audio.name, flush=True)
        cfg.setdefault("output_dir", "")
        if not cfg["output_dir"]:
            cfg["output_dir"] = str(ROOT / "output")
    else:
        audio = Path(a.audio)
    if not cfg.get("title"):
        stem = re.sub(r"[\[\(].*?[\]\)]", " ", audio.stem.replace("_", " "))
        stem = re.sub(r"\s+", " ", stem).strip(" -")
        cfg["artist"], cfg["title"] = (stem.split(" - ", 1) + [""])[:2] if " - " in stem else ("", stem)
    names = [t["name"] for t in json.load(open(APP / "templates.json", encoding="utf-8"))["templates"]]
    tpl = cfg.get("template") or "auto"
    if tpl == "auto":  # same song -> same look, different songs -> different looks
        import zlib

        cfg["template"] = names[zlib.crc32(audio.stem.lower().encode("utf-8")) % len(names)]
        cfg["use_template_defaults"] = True
    elif tpl == "random":
        import random

        cfg["template"] = random.choice(names)
        cfg["use_template_defaults"] = True
    print("style:", cfg["template"], flush=True)
    slug = re.sub(r"[^a-z0-9]+", "-", audio.stem.lower()).strip("-")[:48] or "song"
    proj = ROOT / "projects" / slug
    work = proj / "work"
    (proj / "assets").mkdir(parents=True, exist_ok=True)
    work.mkdir(exist_ok=True)
    for f in ("hyperframes.json", "package.json", "meta.json"):
        if not (proj / f).exists() and (SCAFFOLD / f).exists():
            shutil.copy(SCAFFOLD / f, proj / f)
    (proj / "meta.json").write_text(json.dumps({"id": slug, "name": slug}), encoding="utf-8")

    say(2, "Reading the audio")
    song = proj / "assets" / "song.mp3"
    do(["ffmpeg", "-y", "-v", "error", "-i", str(audio), "-vn", "-ar", "48000", "-ac", "2", "-b:a", "256k", str(song)])
    do(["ffmpeg", "-y", "-v", "error", "-i", str(song), "-ar", "44100", "-ac", "2", str(work / "song.wav")])
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                         str(song)], text=True).strip())
    cfg["duration"] = dur

    say(6, "Finding the beat")
    try:
        txt = "\n".join(hf(["beats", "assets/song.mp3", "--json"], proj, quiet=False))
        data = json.loads(txt[txt.index("{"):])
        json.dump({"beatTimes": data.get("beatTimes", [])}, open(work / "beats.json", "w", encoding="utf-8"))
    except Exception:
        json.dump({"beatTimes": []}, open(work / "beats.json", "w", encoding="utf-8"))

    model = cfg.get("model", "small.en")
    words_final = work / "words_final.json"
    if cfg.get("reuse_lyrics") and words_final.exists():
        say(40, "Reusing the saved lyric timings")
    else:
        say(10, "Listening for the lyrics (full mix)")
        mix = transcribe(song, work / "words_mix.json", model)
        voc = None
        if cfg.get("isolate_vocals", True):
            say(22, "Isolating the vocals")
            try:
                separate(work / "song.wav", work / "vocals.wav")
                say(32, "Listening again (vocals only)")
                voc = transcribe(work / "vocals.wav", work / "words_voc.json", model)
            except Exception as e:  # separation is a bonus, never a blocker
                print("vocal isolation skipped:", e, flush=True)
        final = merge(mix, voc)
        if sum(len(s["words"]) for s in final) < 5:
            raise RuntimeError("No lyrics were heard in this audio (instrumental, or not English).")
        json.dump(final, open(words_final, "w", encoding="utf-8"), indent=1)

    say(42, "Designing the animation")
    cfg_path = work / "config.json"
    json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), indent=1)
    do([sys.executable, str(APP / "build.py"), str(words_final), "--proj", str(proj), "--work", str(work),
        "--config", str(cfg_path)])

    if cfg.get("stop_before_render"):
        say(100, f"DONE {proj}")
        return
    out_dir = Path(cfg.get("output_dir") or audio.parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = {"portrait": " (9x16)", "post": " (4x5)"}.get(cfg.get("format"), "")
    out = out_dir / f"{audio.stem} - lyric video{tag}.mp4"
    q = cfg.get("quality", "standard")
    args = ["render", "-o", str(out)]
    args += {"draft": ["--quality", "draft"], "high": ["--crf", "18"]}.get(q, ["--crf", "23"])
    say(45, "Rendering the video (the long step)")
    for line in hf(args, proj, quiet=False):
        m = re.search(r'@hf-progress \{"code":"(\w+)","done":([\d.]+),"total":([\d.]+)', line)
        if m:
            code, done, total = m.group(1), float(m.group(2)), float(m.group(3))
            frac = done / max(total, 1)
            if code == "capture":
                say(45 + int(38 * frac), f"Rendering frame {int(done)} of {int(total)}")
            elif code == "encode":
                say(83 + int(13 * frac), f"Encoding frame {int(done)} of {int(total)}")
            elif code == "assemble":
                say(97, "Adding the audio")
    if not out.exists() or out.stat().st_size < 100000:
        raise RuntimeError("The render finished without producing a video.")
    say(100, f"DONE {out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"@@ -1 {e}", flush=True)
        sys.exit(1)
