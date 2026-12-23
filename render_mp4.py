import base64
import math
import os
import random
import struct
import subprocess
import wave
from pathlib import Path
from playwright.sync_api import sync_playwright

ARTIFACT_DIR = Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/8eaf2a21-91a3-45a9-b8f1-b769f35f6f53")
HTML_PATH = ARTIFACT_DIR / "indian_doctor_doom_reel.html"
SCRATCH_DIR = ARTIFACT_DIR / "scratch"
FRAMES_DIR = SCRATCH_DIR / "frames"
WAV_PATH = SCRATCH_DIR / "reel_audio.wav"
OUT_MP4 = ARTIFACT_DIR / "indian_doctor_doom_reel.mp4"

FPS = 30
DURATION = 22.0
TOTAL_FRAMES = int(FPS * DURATION)
SAMPLE_RATE = 44100


def generate_audio(wav_path: Path):
    num_samples = int(DURATION * SAMPLE_RATE)
    buf = [0.0] * num_samples

    def add_tone(start_s, dur_s, f1, f2, wave_type="triangle", vol=0.25):
        s0 = int(start_s * SAMPLE_RATE)
        n = int(dur_s * SAMPLE_RATE)
        phase = 0.0
        for i in range(n):
            idx = s0 + i
            if idx >= num_samples:
                break
            frac = i / max(1, n)
            freq = f1 * ((f2 / max(1.0, f1)) ** frac)
            phase += 2.0 * math.pi * freq / SAMPLE_RATE
            if wave_type == "sine":
                val = math.sin(phase)
            elif wave_type == "triangle":
                val = 2.0 / math.pi * math.asin(math.sin(phase))
            elif wave_type == "sawtooth":
                val = 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
            else:
                val = 1.0 if math.sin(phase) >= 0 else -1.0
            env = min(1.0, i / (0.02 * SAMPLE_RATE)) * ((1.0 - frac) ** 1.6)
            buf[idx] += val * vol * env

    def add_noise(start_s, dur_s, vol=0.2):
        s0 = int(start_s * SAMPLE_RATE)
        n = int(dur_s * SAMPLE_RATE)
        lp = 0.0
        for i in range(n):
            idx = s0 + i
            if idx >= num_samples:
                break
            frac = i / max(1, n)
            raw = random.uniform(-1.0, 1.0)
            lp = lp * 0.82 + raw * 0.18
            env = (1.0 - frac) ** 1.8
            buf[idx] += lp * vol * env

    # Scene 1 (0.0s): Sitcom plucky intro
    add_tone(0.05, 0.18, 330, 340, "triangle", 0.22)
    add_tone(0.22, 0.22, 440, 440, "triangle", 0.22)

    # Scene 2 (4.0s): Dramatic Doom bass + thunder crackle
    add_tone(4.00, 0.95, 110, 38, "sawtooth", 0.35)
    add_noise(4.02, 0.65, 0.35)
    add_tone(4.12, 0.70, 220, 146, "square", 0.12)

    # Scene 3 (9.0s): Rising suspense
    add_tone(9.00, 0.65, 260, 420, "triangle", 0.22)
    add_tone(9.55, 0.18, 600, 380, "sine", 0.18)

    # Scene 4 (13.5s): Cosmic green power-up + thunder
    add_tone(13.50, 0.55, 90, 260, "sawtooth", 0.26)
    add_noise(13.55, 0.75, 0.38)
    add_tone(13.85, 0.90, 130, 46, "sawtooth", 0.30)

    # Scene 5 (18.0s): Stamp thud + sad trombone
    add_tone(18.70, 0.20, 140, 42, "triangle", 0.42)
    add_tone(19.05, 0.26, 293, 277, "sawtooth", 0.16)
    add_tone(19.32, 0.26, 277, 261, "sawtooth", 0.16)
    add_tone(19.60, 0.60, 261, 215, "sawtooth", 0.16)

    with wave.open(str(wav_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for s in buf:
            clamped = max(-0.95, min(0.95, s))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def render_frames(frames_dir: Path):
    frames_dir.mkdir(parents=True, exist_ok=True)
    # Prepare a deterministic patched copy of the HTML that exposes window.__renderAt(t)
    html_src = HTML_PATH.read_text(encoding="utf-8")
    patched_html = html_src.replace(
        "requestAnimationFrame(tick);",
        "isPlaying = false; window.__renderAt = (t) => { currentTime = t; renderFrame(t); return canvas.toDataURL('image/png'); };"
    )
    patched_path = SCRATCH_DIR / "render_head.html"
    patched_path.write_text(patched_html, encoding="utf-8")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            headless=True,
            args=["--no-sandbox", "--disable-gpu"],
        )
        page = browser.new_page(viewport={"width": 800, "height": 1400})
        page.goto(patched_path.as_uri(), wait_until="domcontentloaded")
        page.wait_for_function("() => typeof window.__renderAt === 'function'")

        for i in range(TOTAL_FRAMES):
            t = i / FPS
            data_url = page.evaluate("(t) => window.__renderAt(t)", t)
            b64 = data_url.split(",", 1)[1]
            (frames_dir / f"frame_{i:04d}.png").write_bytes(base64.b64decode(b64))

        browser.close()


def main():
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    print("Generating WAV audio...")
    generate_audio(WAV_PATH)
    print(f"Rendering {TOTAL_FRAMES} frames at {FPS}fps...")
    render_frames(FRAMES_DIR)
    print("Encoding MP4 with ffmpeg...")
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(FPS),
        "-i", str(FRAMES_DIR / "frame_%04d.png"),
        "-i", str(WAV_PATH),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "medium",
        "-crf", "20",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    subprocess.run(cmd, check=True)
    print(f"Done: {OUT_MP4} ({OUT_MP4.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
