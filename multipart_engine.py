import os
import re
import struct
import subprocess
import tempfile
import cv2
import imageio_ffmpeg
import numpy as np
from safe_path import safe_output_path

from binary_engine import VIDEO_PRESETS, _safe_remove, _get_ffmpeg_exe


def _overhead_for_block(block_size):
    """Calibrated overhead factors matching actual lossless H.264 output."""
    if block_size == 2:
        return 14.9
    elif block_size == 4:
        return 29.8
    return 59.6


def _natural_sort_key(filename):
    """Sort filenames numerically so Part_2 comes before Part_10."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", filename)]


def generate_package_options(file_path, fps=30):
    """Generate selectable multi-part video packages for a given file."""
    if not os.path.isfile(file_path):
        return []

    file_size = os.path.getsize(file_path)
    filename_len = len(os.path.basename(file_path).encode("utf-8"))
    total_payload_bytes = 12 + filename_len + file_size

    # Offer packages across popular presets and part counts
    selected_presets = ["480p Ultra", "720p Ultra", "1080p Medium", "1080p Mega", "2K Mega"]
    part_counts = [2, 3, 5, 10, 20]

    packages = []
    for preset_name in selected_presets:
        w, h, block_size, _ = VIDEO_PRESETS[preset_name]
        overhead = _overhead_for_block(block_size)
        cols = w // block_size
        rows = h // block_size
        bits_per_frame = cols * rows

        for count in part_counts:
            bytes_per_part = int(np.ceil(total_payload_bytes / count))
            # Skip tiny pointless splits for very small files
            if count > 2 and bytes_per_part < 64 * 1024:
                continue

            bits_per_part = bytes_per_part * 8
            frames_per_part = int(np.ceil(bits_per_part / bits_per_frame))
            dur_per_part = frames_per_part / fps if fps > 0 else 0.0
            est_mb_per_video = max(
                ((bytes_per_part * overhead) + (frames_per_part * 4096)) / (1024 * 1024),
                0.1,
            )

            label = (
                f"{preset_name}  |  {count} Videos  |  "
                f"~{est_mb_per_video:.1f} MB / video  |  ~{dur_per_part:.1f}s each"
            )
            packages.append({
                "label": label,
                "preset_name": preset_name,
                "part_count": count,
                "est_mb_per_video": est_mb_per_video,
                "dur_per_part": dur_per_part,
                "bytes_per_part": bytes_per_part,
            })

    return packages


def _encode_single_chunk(chunk_bytes, output_mp4, width, height, block_size, fps, controller=None):
    """Encode a single byte chunk into a lossless MP4 atomically."""
    cols = width // block_size
    rows = height // block_size
    bits_per_frame = cols * rows
    grid_w = cols * block_size
    grid_h = rows * block_size

    bits = np.unpackbits(np.frombuffer(chunk_bytes, dtype=np.uint8))
    total_bits = len(bits)
    total_frames = int(np.ceil(total_bits / bits_per_frame))

    out_dir = os.path.dirname(os.path.abspath(output_mp4))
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
                return False, "Cancelled by user."

            start = i * bits_per_frame
            end = start + bits_per_frame
            c = bits[start:end]
            if len(c) < bits_per_frame:
                c = np.pad(c, (0, bits_per_frame - len(c)), "constant")

            grid = (c.reshape((rows, cols)) * 255).astype(np.uint8)
            blocks = grid.repeat(block_size, axis=0).repeat(block_size, axis=1)

            frame_gray = np.zeros((height, width), dtype=np.uint8)
            frame_gray[:grid_h, :grid_w] = blocks
            frame_bgr = cv2.cvtColor(frame_gray, cv2.COLOR_GRAY2BGR)
            out.write(frame_bgr)

        out.release()
        out = None

        if controller and controller.wait_if_paused():
            return False, "Cancelled by user."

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
            return False, "Cancelled by user."

        if proc.returncode != 0:
            err = stderr_bytes.decode("utf-8", errors="replace")
            return False, f"FFmpeg error: {err[-200:]}"

        if not os.path.exists(temp_mp4) or os.path.getsize(temp_mp4) == 0:
            return False, "Empty output video."

        os.replace(temp_mp4, output_mp4)
        committed = True
        return True, "OK"
    finally:
        if out is not None:
            out.release()
        if controller:
            controller.set_process(None)
        _safe_remove(temp_avi)
        if not committed:
            _safe_remove(temp_mp4)


def encode_multipart_package(
    input_file,
    output_base_folder,
    preset_name,
    part_count,
    fps=30,
    progress_callback=None,
    controller=None,
):
    """Split a file into N ordered lossless MP4 videos inside a dedicated folder."""
    if not os.path.isfile(input_file):
        return False, "Input file not found."
    if preset_name not in VIDEO_PRESETS:
        return False, "Invalid preset."

    width, height, block_size, _ = VIDEO_PRESETS[preset_name]

    with open(input_file, "rb") as f:
        file_bytes = f.read()

    if len(file_bytes) == 0:
        return False, "Input file is empty."

    orig_name = os.path.basename(input_file)
    orig_stem = os.path.splitext(orig_name)[0]
    filename_bytes = orig_name.encode("utf-8")

    # Master header placed at the start of Part 001:
    # 4 bytes total_data_len + 2 bytes filename_len + 2 bytes block_size + 4 bytes part_count + filename
    master_header = (
        struct.pack(">IHH I", len(file_bytes), len(filename_bytes), block_size, part_count)
        + filename_bytes
    )
    full_stream = master_header + file_bytes

    total_len = len(full_stream)
    chunk_size = int(np.ceil(total_len / part_count))

    from datetime import datetime
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    package_folder = os.path.join(output_base_folder, f"LyraFrame_MultiPart_{orig_stem}_{ts}")
    os.makedirs(package_folder, exist_ok=True)

    created_files = []

    try:
        for idx in range(part_count):
            if controller and controller.wait_if_paused():
                raise RuntimeError("Cancelled by user. Package rolled back.")

            start = idx * chunk_size
            end = min(start + chunk_size, total_len)
            raw_chunk = full_stream[start:end]

            # Per-part header: 4 bytes chunk_len + 2 bytes block_size + 2 bytes part_index
            part_header = struct.pack(">IHH", len(raw_chunk), block_size, idx + 1)
            part_payload = part_header + raw_chunk

            part_path = os.path.join(package_folder, f"Part_{idx + 1:03d}.mp4")
            ok, msg = _encode_single_chunk(
                part_payload, part_path, width, height, block_size, fps, controller
            )
            if not ok:
                raise RuntimeError(f"Part {idx + 1} failed: {msg}")

            created_files.append(part_path)
            if progress_callback:
                progress_callback((idx + 1) / part_count)

        return True, f"Created {len(created_files)} videos inside:\n{package_folder}"
    except Exception as exc:
        # Rollback entire package folder contents on failure or cancel
        for p in created_files:
            _safe_remove(p)
        if os.path.isdir(package_folder) and not os.listdir(package_folder):
            try:
                os.rmdir(package_folder)
            except OSError:
                pass
        return False, str(exc)


def _decode_single_part(video_path, controller=None):
    """Read one part video and return (part_index, chunk_bytes) or raise RuntimeError."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open {os.path.basename(video_path)}")

    try:
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        ret, first_frame = cap.read()
        if not ret:
            raise RuntimeError(f"No readable frames in {os.path.basename(video_path)}")

        first_gray = cv2.cvtColor(first_frame, cv2.COLOR_BGR2GRAY)
        detected_block = None
        for candidate in (2, 4, 8):
            cols = width // candidate
            rows = height // candidate
            if cols <= 0 or rows <= 0:
                continue
            region = first_gray[: rows * candidate, : cols * candidate]
            center = candidate // 2
            bits = (region[center::candidate, center::candidate] > 127).astype(np.uint8).flatten()
            if len(bits) < 64:
                continue
            c_len, b_size, p_idx = struct.unpack(">IHH", np.packbits(bits[:64]).tobytes())
            if b_size == candidate and c_len > 0 and p_idx >= 1:
                detected_block = candidate
                break

        if detected_block is None:
            raise RuntimeError(f"Invalid header in {os.path.basename(video_path)}")

        cols = width // detected_block
        rows = height // detected_block
        grid_w = cols * detected_block
        grid_h = rows * detected_block
        center = detected_block // 2

        all_bits = [
            (first_gray[:grid_h, :grid_w][center::detected_block, center::detected_block] > 127)
            .astype(np.uint8)
            .flatten()
        ]

        while True:
            if controller and controller.wait_if_paused():
                raise RuntimeError("Cancelled by user.")
            ret, frame = cap.read()
            if not ret:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sampled = gray[:grid_h, :grid_w][center::detected_block, center::detected_block]
            all_bits.append((sampled > 127).astype(np.uint8).flatten())

        full_bytes = np.packbits(np.concatenate(all_bits)).tobytes()
        chunk_len, _, part_idx = struct.unpack(">IHH", full_bytes[:8])
        if 8 + chunk_len > len(full_bytes):
            raise RuntimeError(f"Incomplete data in {os.path.basename(video_path)}")

        return part_idx, full_bytes[8 : 8 + chunk_len]
    finally:
        cap.release()


def decode_multipart_folder(
    input_folder, output_folder, progress_callback=None, controller=None
):
    """Decode all MP4 part videos in alphabetical/numeric order and restore the original file."""
    if not os.path.isdir(input_folder):
        return False, "Selected folder does not exist."

    mp4_files = [f for f in os.listdir(input_folder) if f.lower().endswith(".mp4")]
    if not mp4_files:
        return False, "No .mp4 videos found in the selected folder."

    mp4_files.sort(key=_natural_sort_key)
    temp_out = None
    committed = False

    try:
        chunks = []
        total = len(mp4_files)
        for i, fname in enumerate(mp4_files):
            if controller and controller.wait_if_paused():
                return False, "Cancelled by user. Nothing was saved."

            path = os.path.join(input_folder, fname)
            part_idx, data = _decode_single_part(path, controller)
            chunks.append((part_idx, data))

            if progress_callback:
                progress_callback((i + 1) / total)

        # Ensure chunks are assembled in exact part order
        chunks.sort(key=lambda x: x[0])
        full_stream = b"".join(d for _, d in chunks)

        if len(full_stream) < 12:
            return False, "Combined stream is too short or corrupted."

        total_data_len, name_len, _, _ = struct.unpack(">IHHI", full_stream[:12])
        header_end = 12 + name_len
        if header_end + total_data_len > len(full_stream):
            return False, "Missing video parts! Cannot reconstruct full file."

        filename = full_stream[12:header_end].decode("utf-8", errors="replace")
        file_data = full_stream[header_end : header_end + total_data_len]

        os.makedirs(output_folder, exist_ok=True)
        final_path = safe_output_path(output_folder, filename)

        fd, temp_out = tempfile.mkstemp(dir=output_folder)
        os.close(fd)
        with open(temp_out, "wb") as f:
            f.write(file_data)

        if os.path.getsize(temp_out) != total_data_len:
            return False, "Integrity check failed. Rolled back."

        os.replace(temp_out, final_path)
        committed = True
        return True, final_path
    except Exception as exc:
        return False, f"Restore failed (rolled back): {exc}"
    finally:
        if not committed:
            _safe_remove(temp_out)