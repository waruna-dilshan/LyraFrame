import os
import struct
import subprocess
import tempfile
import threading
import time
import cv2
import imageio_ffmpeg
import numpy as np
from safe_path import safe_output_path


# User-friendly presets: (width, height, block_size, description)
VIDEO_PRESETS = {
    "480p Low":      (854, 480, 8,  "Best safety, longest video"),
    "480p Medium":   (854, 480, 4,  "Balanced SD size & safety"),
    "480p Ultra":    (854, 480, 2,  "Compact SD, shorter video"),
    "720p Medium":   (1280, 720, 4, "Balanced HD size & safety"),
    "720p Ultra":    (1280, 720, 2, "Fast HD, high density"),
    "1080p Medium":  (1920, 1080, 4, "Recommended Full HD"),
    "1080p Mega":    (1920, 1080, 2, "High speed Full HD"),
    "2K Mega":       (2560, 1440, 2, "Ultra dense 2K video"),
    "4K Ultimate":   (3840, 2160, 2, "Maximum speed, shortest video"),
}


class TaskController:
    """Thread-safe controller for Pause, Resume, and Stop actions."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()  # Set means running; cleared means paused
        self._active_process = None
        self._lock = threading.Lock()

    def reset(self):
        self.stop_event.clear()
        self.pause_event.set()
        with self._lock:
            self._active_process = None

    def pause(self):
        self.pause_event.clear()

    def resume(self):
        self.pause_event.set()

    def is_paused(self):
        return not self.pause_event.is_set()

    def is_stopped(self):
        return self.stop_event.is_set()

    def stop(self):
        self.stop_event.set()
        self.pause_event.set()  # Unblock paused threads so they can exit
        with self._lock:
            if self._active_process and self._active_process.poll() is None:
                try:
                    self._active_process.terminate()
                except Exception:
                    pass

    def set_process(self, proc):
        with self._lock:
            self._active_process = proc

    def wait_if_paused(self):
        """Block execution while paused; returns True if stop was requested."""
        while not self.pause_event.is_set():
            if self.stop_event.is_set():
                return True
            time.sleep(0.05)
        return self.stop_event.is_set()


def _safe_remove(path):
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def _get_ffmpeg_exe():
    return imageio_ffmpeg.get_ffmpeg_exe()


def estimate_all_presets(file_path, fps=30):
    """Calculate duration and realistic estimated video size for every preset."""
    if not os.path.isfile(file_path):
        return []

    file_size = os.path.getsize(file_path)
    filename_len = len(os.path.basename(file_path).encode("utf-8"))
    total_bytes = 8 + filename_len + file_size
    total_bits = total_bytes * 8

    estimates = []
    for preset_name, (w, h, block_size, desc) in VIDEO_PRESETS.items():
        cols = w // block_size
        rows = h // block_size
        bits_per_frame = cols * rows
        bytes_per_frame = bits_per_frame // 8

        total_frames = int(np.ceil(total_bits / bits_per_frame)) if bits_per_frame > 0 else 0
        duration_sec = total_frames / fps if fps > 0 else 0.0

        # Calibrated overhead factors based on actual 1.09 GB output for 74.9 MB input
        if block_size == 2:
            overhead = 14.9
        elif block_size == 4:
            overhead = 29.8
        else:  # 8x8 blocks
            overhead = 59.6

        raw_est_bytes = (total_bytes * overhead) + (total_frames * 4096)
        est_mb = max(raw_est_bytes / (1024 * 1024), 0.1)

        estimates.append({
            "name": preset_name,
            "width": w,
            "height": h,
            "bytes_per_frame": bytes_per_frame,
            "total_frames": total_frames,
            "duration_sec": duration_sec,
            "est_size_mb": est_mb,
            "desc": desc,
        })

    return estimates


def encode_file_to_binary_video(
    input_file,
    output_video,
    preset_name="1080p Medium",
    fps=30,
    progress_callback=None,
    controller=None,
):
    """Convert any file into a B&W video with atomic commit, rollback, pause, and stop."""
    if not os.path.isfile(input_file):
        return False, "Input file not found."

    if preset_name not in VIDEO_PRESETS:
        return False, "Invalid quality preset selected."

    width, height, block_size, _ = VIDEO_PRESETS[preset_name]
    cols = width // block_size
    rows = height // block_size
    bits_per_frame = cols * rows
    grid_w = cols * block_size
    grid_h = rows * block_size

    with open(input_file, "rb") as f:
        file_bytes = f.read()

    if len(file_bytes) == 0:
        return False, "Input file is empty."

    filename_bytes = os.path.basename(input_file).encode("utf-8")
    if len(filename_bytes) > 65535:
        return False, "Filename is too long."

    header = struct.pack(">IHH", len(file_bytes), len(filename_bytes), block_size) + filename_bytes
    full_payload = header + file_bytes

    bits = np.unpackbits(np.frombuffer(full_payload, dtype=np.uint8))
    total_bits = len(bits)
    total_frames = int(np.ceil(total_bits / bits_per_frame))

    out_dir = os.path.dirname(os.path.abspath(output_video))
    os.makedirs(out_dir, exist_ok=True)

    fd1, temp_avi = tempfile.mkstemp(suffix=".avi", dir=out_dir)
    os.close(fd1)
    fd2, temp_mp4 = tempfile.mkstemp(suffix=".mp4", dir=out_dir)
    os.close(fd2)

    out = None
    committed = False

    try:
        fourcc = cv2.VideoWriter_fourcc(*"FFV1")
        out = cv2.VideoWriter(temp_avi, fourcc, fps, (width, height))
        if not out.isOpened():
            return False, "Failed to initialize video writer."

        for i in range(total_frames):
            if controller and controller.wait_if_paused():
                return False, "Cancelled by user. Temporary files rolled back."

            start = i * bits_per_frame
            end = start + bits_per_frame
            chunk = bits[start:end]

            if len(chunk) < bits_per_frame:
                chunk = np.pad(chunk, (0, bits_per_frame - len(chunk)), "constant")

            grid = (chunk.reshape((rows, cols)) * 255).astype(np.uint8)
            blocks = grid.repeat(block_size, axis=0).repeat(block_size, axis=1)

            frame_gray = np.zeros((height, width), dtype=np.uint8)
            frame_gray[:grid_h, :grid_w] = blocks
            frame_bgr = cv2.cvtColor(frame_gray, cv2.COLOR_GRAY2BGR)
            out.write(frame_bgr)

            if progress_callback and total_frames > 0:
                progress_callback(((i + 1) / total_frames) * 0.85)

        out.release()
        out = None

        if controller and controller.wait_if_paused():
            return False, "Cancelled by user. Temporary files rolled back."

        ffmpeg = _get_ffmpeg_exe()
        cmd = [
            ffmpeg, "-y",
            "-i", temp_avi,
            "-c:v", "libx264",
            "-qp", "0",
            "-pix_fmt", "yuv444p",
            "-preset", "medium",
            temp_mp4,
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if controller:
            controller.set_process(proc)

        _, stderr_bytes = proc.communicate()

        if controller and controller.is_stopped():
            return False, "Cancelled by user. Temporary files rolled back."

        if proc.returncode != 0:
            err = stderr_bytes.decode("utf-8", errors="replace")
            return False, f"Video export failed: {err[-200:]}"

        if not os.path.exists(temp_mp4) or os.path.getsize(temp_mp4) == 0:
            return False, "Output video verification failed. Rolled back."

        # Atomic replace so no partial/corrupt file is ever saved
        os.replace(temp_mp4, output_video)
        committed = True

        if progress_callback:
            progress_callback(1.0)

        return True, f"Video created successfully ({preset_name}, {total_frames} frames)."
    except Exception as exc:
        return False, f"Error occurred (rolled back): {exc}"
    finally:
        if out is not None:
            out.release()
        if controller:
            controller.set_process(None)
        _safe_remove(temp_avi)
        if not committed:
            _safe_remove(temp_mp4)


def _try_read_header(frame_gray, width, height, block_size):
    cols = width // block_size
    rows = height // block_size
    grid_w = cols * block_size
    grid_h = rows * block_size
    center = block_size // 2

    if cols <= 0 or rows <= 0:
        return False

    region = frame_gray[:grid_h, :grid_w]
    sampled = region[center::block_size, center::block_size]
    bits = (sampled > 127).astype(np.uint8).flatten()
    if len(bits) < 64:
        return False

    header_bytes = np.packbits(bits[:64]).tobytes()
    data_len, name_len, stored_block = struct.unpack(">IHH", header_bytes)
    return stored_block == block_size and 1 <= name_len <= 512 and data_len > 0


def decode_binary_video_to_file(
    input_video, output_folder, progress_callback=None, controller=None
):
    """Auto-detect format and recover file with atomic save, rollback, pause, and stop."""
    cap = cv2.VideoCapture(input_video)
    if not cap.isOpened():
        return False, "Failed to open video file."

    temp_out = None
    committed = False

    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        ret, first_frame = cap.read()
        if not ret:
            return False, "Video contains no readable frames."

        first_gray = cv2.cvtColor(first_frame, cv2.COLOR_BGR2GRAY)
        detected_block = None
        for candidate in (2, 4, 8):
            if _try_read_header(first_gray, width, height, candidate):
                detected_block = candidate
                break

        if detected_block is None:
            return False, "Could not detect valid hidden file data in this video."

        cols = width // detected_block
        rows = height // detected_block
        grid_w = cols * detected_block
        grid_h = rows * detected_block
        center = detected_block // 2

        all_bits = []
        region = first_gray[:grid_h, :grid_w]
        all_bits.append(
            (region[center::detected_block, center::detected_block] > 127).astype(np.uint8).flatten()
        )
        frame_idx = 1

        if progress_callback and total_frames > 0:
            progress_callback(min(frame_idx / total_frames, 1.0))

        while True:
            if controller and controller.wait_if_paused():
                return False, "Cancelled by user. Nothing was saved."

            ret, frame = cap.read()
            if not ret:
                break

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            region = gray[:grid_h, :grid_w]
            sampled = region[center::detected_block, center::detected_block]
            all_bits.append((sampled > 127).astype(np.uint8).flatten())
            frame_idx += 1

            if progress_callback and total_frames > 0:
                progress_callback(min(frame_idx / total_frames, 1.0))

        full_bits = np.concatenate(all_bits)
        full_bytes = np.packbits(full_bits).tobytes()

        if len(full_bytes) < 8:
            return False, "Corrupted or incomplete video header."

        data_len, name_len, _ = struct.unpack(">IHH", full_bytes[:8])
        header_end = 8 + name_len
        if header_end + data_len > len(full_bytes):
            return False, "Video ended before full file could be restored. Rolled back."

        filename = full_bytes[8:header_end].decode("utf-8", errors="replace")
        file_data = full_bytes[header_end : header_end + data_len]

        os.makedirs(output_folder, exist_ok=True)
        final_path = safe_output_path(output_folder, filename)

        fd, temp_out = tempfile.mkstemp(dir=output_folder)
        os.close(fd)
        with open(temp_out, "wb") as f:
            f.write(file_data)

        if os.path.getsize(temp_out) != data_len:
            return False, "File integrity check failed. Rolled back."

        os.replace(temp_out, final_path)
        committed = True
        return True, final_path
    except Exception as exc:
        return False, f"Error occurred (rolled back): {exc}"
    finally:
        cap.release()
        if not committed:
            _safe_remove(temp_out)