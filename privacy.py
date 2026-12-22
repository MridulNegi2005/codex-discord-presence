import os,sys,uuid
from pathlib import Path

def command(action):
    thread = str(uuid.UUID(os.environ["CODEX_THREAD_ID"]))
    folder = Path(__file__).resolve().parent / "private"
    marker = folder / thread
    if action == "on":
        folder.mkdir(exist_ok=True)
        marker.touch()
    elif action == "off":
        marker.unlink(missing_ok=True)
    elif action != "status":
        raise ValueError("Expected on, off or status")
    print("Discord private mode for this thread is", "ON" if marker.exists() else "OFF")

if __name__ == "__main__":
    command(sys.argv[1] if len(sys.argv)>1 else "on")
