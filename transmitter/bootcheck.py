"""The way back from a firmware update that does not work. Not replaced by an update, and free of anything
but files: runs under MicroPython and under Python.

An update writes ota.json before it puts new files in place, and the new firmware removes it once the server
has answered it. check() counts the starts in between and puts the old files back after the third."""
import json
import os

OTA_FILE = "ota.json"
TRIES = 3


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _valid(path):
    return isinstance(path, str) and path.startswith("hambird/") and path.endswith(".py") and ".." not in path and len(path) <= 40


def roll_back(root, files):
    for path in files:
        if not _valid(path):
            continue
        full = root + path
        if _exists(full + ".new"):            # the update stopped before this file was swapped: the old one is in place
            os.remove(full + ".new")
        elif _exists(full + ".old"):
            if _exists(full):
                os.remove(full)
            os.rename(full + ".old", full)
        elif _exists(full):                   # a file the old firmware did not have
            os.remove(full)


def check(root=""):
    """Call before the firmware is imported. Returns "" (nothing pending), "firmware on trial" or
    "firmware rolled back"."""
    try:
        with open(root + OTA_FILE) as f:
            note = json.loads(f.read())
        files, tries = note.get("files", []), int(note.get("tries", 0)) + 1
    except OSError:
        return ""
    except (ValueError, TypeError, AttributeError):
        os.remove(root + OTA_FILE)
        return ""
    if tries > TRIES:
        roll_back(root, files)
        os.remove(root + OTA_FILE)
        return "firmware rolled back"
    note["tries"] = tries
    with open(root + OTA_FILE, "w") as f:
        f.write(json.dumps(note))
    return "firmware on trial"
