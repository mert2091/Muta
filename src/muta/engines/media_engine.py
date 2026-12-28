from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from muta.core.job_object import WindowsJobObject
from muta.core.toolchain import Toolchain


class MediaEngine:
    def __init__(self, toolchain: Toolchain) -> None:
        self._tc = toolchain

    def _run_ffmpeg(self, args: list[str]) -> None:
        ffmpeg = self._tc.require("ffmpeg")
        cmd = [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", *args]
        creation = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        with WindowsJobObject() as job:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=creation,
            )
            job.assign_popen(proc)
            _, err = proc.communicate()
            if proc.returncode != 0:
                raise RuntimeError(f"FFmpeg hatası: {err.strip() or proc.returncode}")

    def probe_duration(self, input_path: Path) -> float:
        ffprobe = self._tc.require("ffprobe")
        creation = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        out = subprocess.check_output(
            [
                str(ffprobe),
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(input_path),
            ],
            text=True,
            creationflags=creation,
        )
        data = json.loads(out)
        return float(data.get("format", {}).get("duration", 0.0))

    def convert(
        self,
        input_path: Path,
        target_format: str,
        out_dir: Path,
        video_crf: int = 23,
        audio_bitrate: str = "192k",
    ) -> Path:
        fmt = target_format.lower().lstrip(".")
        out_path = out_dir / f"{input_path.stem}.{fmt}"

        if fmt == "gif":
            vf = "fps=15,scale=640:-1:flags=lanczos"
            self._run_ffmpeg(["-i", str(input_path), "-vf", vf, str(out_path)])
        elif fmt in ("png", "jpg", "jpeg"):
            # Extract clean still frame from animated GIF or video without image2 pattern crash
            self._run_ffmpeg(["-i", str(input_path), "-frames:v", "1", "-update", "1", str(out_path)])
        elif fmt == "webp":
            self._run_ffmpeg(["-i", str(input_path), "-loop", "0", str(out_path)])
        elif fmt == "mp3":
            self._run_ffmpeg(["-i", str(input_path), "-vn", "-b:a", audio_bitrate, str(out_path)])
        elif fmt == "m4a":
            self._run_ffmpeg(["-i", str(input_path), "-vn", "-c:a", "aac", "-b:a", audio_bitrate, str(out_path)])
        elif fmt == "aac":
            self._run_ffmpeg(["-i", str(input_path), "-vn", "-c:a", "aac", "-b:a", audio_bitrate, str(out_path)])
        elif fmt == "ogg":
            self._run_ffmpeg(["-i", str(input_path), "-vn", "-b:a", audio_bitrate, str(out_path)])
        elif fmt == "opus":
            self._run_ffmpeg(["-i", str(input_path), "-vn", "-c:a", "libopus", "-b:a", audio_bitrate, str(out_path)])
        elif fmt == "wma":
            self._run_ffmpeg(["-i", str(input_path), "-vn", "-c:a", "wmav2", "-b:a", audio_bitrate, str(out_path)])
        elif fmt in ("wav", "flac", "aiff"):
            self._run_ffmpeg(["-i", str(input_path), "-vn", str(out_path)])
        elif fmt in ("mp4", "mov", "mkv"):
            self._run_ffmpeg([
                "-i", str(input_path),
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(video_crf),
                "-c:a", "aac", "-b:a", audio_bitrate,
                "-movflags", "+faststart",
                str(out_path),
            ])
        elif fmt == "avi":
            self._run_ffmpeg([
                "-i", str(input_path),
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(video_crf),
                "-c:a", "mp3", "-b:a", audio_bitrate,
                str(out_path),
            ])
        else:
            self._run_ffmpeg(["-i", str(input_path), str(out_path)])
        return out_path

    def compress(self, input_path: Path, out_dir: Path, crf: int = 28) -> Path:
        ext = input_path.suffix.lower().lstrip(".")
        if ext in ("mp3", "wav", "m4a", "aac", "flac", "ogg", "opus", "wma", "aiff"):
            out_path = out_dir / f"{input_path.stem}_compressed.mp3"
            self._run_ffmpeg(["-i", str(input_path), "-b:a", "128k", str(out_path)])
        else:
            out_path = out_dir / f"{input_path.stem}_compressed.mp4"
            self._run_ffmpeg([
                "-i", str(input_path),
                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-preset", "medium",
                "-c:a", "aac", "-b:a", "128k",
                str(out_path),
            ])
        return out_path

    def mute_video(self, input_path: Path, out_dir: Path) -> Path:
        out_path = out_dir / f"{input_path.stem}_muted{input_path.suffix}"
        self._run_ffmpeg(["-i", str(input_path), "-c:v", "copy", "-an", str(out_path)])
        return out_path

    def trim(self, input_path: Path, start_sec: float, end_sec: float, out_dir: Path) -> Path:
        if end_sec <= start_sec:
            raise ValueError("Bitiş zamanı başlangıçtan büyük olmalıdır.")
        out_path = out_dir / f"{input_path.stem}_trimmed{input_path.suffix}"
        duration = end_sec - start_sec
        self._run_ffmpeg([
            "-ss", f"{start_sec:.3f}",
            "-i", str(input_path),
            "-t", f"{duration:.3f}",
            "-avoid_negative_ts", "make_zero",
            "-c", "copy",
            str(out_path),
        ])
        return out_path

    def change_speed(self, input_path: Path, factor: float, out_dir: Path) -> Path:
        if factor <= 0.25 or factor > 4.0:
            raise ValueError("Hız çarpanı 0.25 ile 4.0 arasında olmalıdır.")
        out_path = out_dir / f"{input_path.stem}_{factor:g}x.mp4"
        pts = 1.0 / factor
        # Build atempo chain (ffmpeg atempo accepts 0.5..2.0)
        atempo_parts: list[str] = []
        rem = factor
        while rem > 2.0:
            atempo_parts.append("atempo=2.0")
            rem /= 2.0
        while rem < 0.5:
            atempo_parts.append("atempo=0.5")
            rem /= 0.5
        atempo_parts.append(f"atempo={rem:.4f}")
        af = ",".join(atempo_parts)
        try:
            self._run_ffmpeg([
                "-i", str(input_path),
                "-filter:v", f"setpts={pts:.4f}*PTS",
                "-filter:a", af,
                str(out_path),
            ])
        except RuntimeError:
            # Video without audio stream fallback
            self._run_ffmpeg([
                "-i", str(input_path),
                "-filter:v", f"setpts={pts:.4f}*PTS",
                "-an",
                str(out_path),
            ])
        return out_path

    def normalize_audio(self, input_path: Path, out_dir: Path) -> Path:
        out_path = out_dir / f"{input_path.stem}_normalized{input_path.suffix}"
        self._run_ffmpeg([
            "-i", str(input_path),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            str(out_path),
        ])
        return out_path

    def join_videos(self, input_paths: list[Path], out_dir: Path) -> Path:
        if len(input_paths) < 2:
            raise ValueError("Birleştirmek için en az 2 video gerekir.")
        list_file = out_dir / "concat_list.txt"
        lines = [f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in input_paths]
        list_file.write_text("\n".join(lines), encoding="utf-8")
        out_path = out_dir / f"{input_paths[0].stem}_joined.mp4"
        self._run_ffmpeg([
            "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(out_path),
        ])
        list_file.unlink(missing_ok=True)
        return out_path

    def crop_vertical_916(self, input_path: Path, out_dir: Path) -> Path:
        out_path = out_dir / f"{input_path.stem}_9x16.mp4"
        self._run_ffmpeg([
            "-i", str(input_path),
            "-vf", "crop=min(iw\\,ih*9/16):ih:(iw-ow)/2:0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
            "-c:a", "copy",
            str(out_path),
        ])
        return out_path

    def compress_to_target_mb(self, input_path: Path, out_dir: Path, target_mb: float) -> Path:
        dur = max(1.0, self.probe_duration(input_path))
        total_kbps = (float(target_mb) * 0.92 * 8192.0) / dur
        audio_kbps = 96
        video_kbps = max(180, int(total_kbps - audio_kbps))
        tag = int(round(target_mb))
        out_path = out_dir / f"{input_path.stem}_{tag}mb.mp4"
        self._run_ffmpeg([
            "-i", str(input_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-b:v", f"{video_kbps}k",
            "-maxrate", f"{int(video_kbps * 1.15)}k",
            "-bufsize", f"{int(video_kbps * 2)}k",
            "-c:a", "aac", "-b:a", f"{audio_kbps}k",
            str(out_path),
        ])
        return out_path
