def run(callback):
    try:
        return callback()
    except Exception:  # noqa: BLE001
        return None
