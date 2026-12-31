import os
import struct
import subprocess
import tempfile
import cv2
import imageio_ffmpeg
import numpy as np
from safe_path import safe_output_path


def _get_ffmpeg_exe():
    return imageio_ffmpeg.get_ffmpeg_exe()


def analyze_video(video_path):
    """Analyze the video and return metadata and max capacity in bytes."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return None

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()

    if total_frames <= 0 or width <= 0 or height <= 0:
        return None

    total_bits = width * height * 3 * total_frames
    # Reserve space for header: 4 bytes length + 2 bytes filename length + ~255 bytes filename
    max_bytes = (total_bits // 8) - 261

    return {
        "width": width,
        "height": height,
        "fps": fps,
        "frames": total_frames,
        "max_bytes": max(max_bytes, 0),
    }


def _mux_video_and_audio(temp_avi, original_video, output_video):
    """Convert raw lossless frames to lossless H.264 MP4/container and copy original audio."""
    ffmpeg = _get_ffmpeg_exe()
    ext = os.path.splitext(output_video)[1].lower()

    if ext == ".mp4":
        # libx264rgb with qp 0 is 100% mathematically lossless inside an MP4 container
        cmd = [
            ffmpeg, "-y",
            "-i", temp_avi,
            "-i", original_video,
            "-map", "0:v:0",
            "-map", "1:a:0?",
            "-c:v", "libx264rgb",
            "-qp", "0",
            "-preset", "ultrafast",
            "-c:a", "copy",
            output_video,
        ]
    else:
        cmd = [
            ffmpeg, "-y",
            "-i", temp_avi,
            "-i", original_video,
            "-map", "0:v:0",
            "-map", "1:a:0?",
            "-c:v", "copy",
            "-c:a", "copy",
            output_video,
        ]

    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.returncode == 0, result.stderr.decode("utf-8", errors="replace")


def embed_file(input_video, output_video, secret_file_path, progress_callback=None):
    """Embed any file (PDF, JPG, ZIP, etc.) into video LSBs while preserving audio and quality."""
    info = analyze_video(input_video)
    if info is None:
        return False, "Failed to read input video."

    if not os.path.isfile(secret_file_path):
        return False, "Secret file not found."

    with open(secret_file_path, "rb") as f:
        file_bytes = f.read()

    if len(file_bytes) == 0:
        return False, "Secret file is empty."

    filename_bytes = os.path.basename(secret_file_path).encode("utf-8")
    if len(filename_bytes) > 65535:
        return False, "Filename is too long."

    # Header: 4 bytes file size + 2 bytes filename length + filename bytes
    header = struct.pack(">IH", len(file_bytes), len(filename_bytes)) + filename_bytes
    full_payload = header + file_bytes

    total_payload_bytes = len(full_payload)
    total_video_capacity = (info["width"] * info["height"] * 3 * info["frames"]) // 8
    if total_payload_bytes > total_video_capacity:
        return (
            False,
            f"File too large! Max capacity is {info['max_bytes']:,} bytes.",
        )

    bits = np.unpackbits(np.frombuffer(full_payload, dtype=np.uint8))
    total_bits = len(bits)
    bit_idx = 0

    fd, temp_avi = tempfile.mkstemp(suffix=".avi")
    os.close(fd)

    try:
        cap = cv2.VideoCapture(input_video)
        fourcc = cv2.VideoWriter_fourcc(*"FFV1")
        out = cv2.VideoWriter(
            temp_avi, fourcc, info["fps"], (info["width"], info["height"])
        )

        if not out.isOpened():
            cap.release()
            return False, "Failed to initialize temporary video writer."

        frame_count = 0
        total_frames = info["frames"]

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if bit_idx < total_bits:
                flat = frame.flatten()
                end_idx = min(bit_idx + len(flat), total_bits)
                chunk = bits[bit_idx:end_idx]
                n = len(chunk)

                flat[:n] = (flat[:n] & 0xFE) | chunk
                frame = flat.reshape(frame.shape)
                bit_idx = end_idx

            out.write(frame)
            frame_count += 1

            if progress_callback and total_frames > 0:
                progress_callback((frame_count / total_frames) * 0.85)

        cap.release()
        out.release()

        ok, err_msg = _mux_video_and_audio(temp_avi, input_video, output_video)
        if not ok:
            return False, f"FFmpeg muxing failed: {err_msg[-300:]}"

        if progress_callback:
            progress_callback(1.0)

        return (
            True,
            f"Embedded '{os.path.basename(secret_file_path)}' ({len(file_bytes):,} bytes) with original audio.",
        )
    finally:
        if os.path.exists(temp_avi):
            os.remove(temp_avi)


def extract_file(stego_video, output_folder, progress_callback=None):
    """Extract hidden file from a stego video and save it with its original filename."""
    cap = cv2.VideoCapture(stego_video)
    if not cap.isOpened():
        return False, "Failed to open stego video."

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    extracted_bits = []
    header_parsed = False
    target_bits = None
    data_len = 0
    name_len = 0
    frame_count = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        lsb = frame.flatten() & 1
        extracted_bits.append(lsb)
        frame_count += 1

        current_total = sum(len(b) for b in extracted_bits)

        # Parse fixed 6-byte (48-bit) header first
        if not header_parsed and current_total >= 48:
            all_so_far = np.concatenate(extracted_bits)
            fixed_header = np.packbits(all_so_far[:48]).tobytes()
            data_len, name_len = struct.unpack(">IH", fixed_header)
            target_bits = (6 + name_len + data_len) * 8
            header_parsed = True

        if progress_callback and total_frames > 0:
            progress_callback(min(frame_count / total_frames, 1.0))

        if header_parsed and current_total >= target_bits:
            break

    cap.release()

    if not header_parsed or target_bits is None:
        return False, "No hidden file header detected in this video."

    all_bits = np.concatenate(extracted_bits)
    if len(all_bits) < target_bits:
        return False, "Video ended before full hidden file could be extracted."

    full_bytes = np.packbits(all_bits[:target_bits]).tobytes()
    filename = full_bytes[6 : 6 + name_len].decode("utf-8", errors="replace")
    file_data = full_bytes[6 + name_len : 6 + name_len + data_len]

    os.makedirs(output_folder, exist_ok=True)
    out_path = safe_output_path(output_folder, filename)

    with open(out_path, "wb") as f:
        f.write(file_data)

    return True, out_path