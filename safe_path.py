import os


def safe_output_path(folder, name):
    name = os.path.basename(name.replace("\\", "/")).replace(":", "_").strip()
    if name in ("", ".", ".."):
        name = "recovered.bin"
    stem, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 1
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path
