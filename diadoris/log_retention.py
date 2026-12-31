def expire_logs(folder):
    """Remove only this application's stale diagnostics, never follow links."""
    import re
    import time
    try:
        if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
            return
        cutoff = time.time() - 86400
        for path in folder.iterdir():
            try:
                if not re.fullmatch('DiaDoris-[0-9]{8}-[0-9]{6}\\.log', path.name):
                    continue
                if path.is_file() and not path.is_symlink() and path.stat().st_mtime < cutoff:
                    with path.open('rb') as stream:
                        header = stream.readline(4096)
                    if not (header.startswith(b'[') and b'ffmpeg' in header.lower() and b'rawvideo' in header):
                        continue
                    path.unlink()
            except OSError:
                continue
    except OSError:
        # Cleanup must not prevent startup on read-only or disconnected storage.
        return
