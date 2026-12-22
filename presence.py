import datetime as dt
import json, os, sqlite3, struct, sys, time, uuid, traceback
from pathlib import Path
import re
import psutil, win32pipe, win32event, win32api
from contextlib import closing

ROOT = Path(__file__).resolve().parent
HOME = Path(os.getenv("CODEX_HOME", ROOT.joinpath("codex-home.txt").read_text().strip() if (ROOT/"codex-home.txt").exists() else Path.home()/".codex"))
CONFIG = ROOT / "settings.json"
CLOCK = ROOT / "today.json"
START = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/CodexPresence.lnk"

def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)

def short_tokens(count):
    if count < 1000:
        return str(count)
    for unit, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M"), (1000, "K")):
        if count >= unit - unit // 20000:
            tenths = (count * 10 + unit // 2) // unit
            return f"{tenths // 10}.{tenths % 10}".removesuffix(".0") + suffix

class OpenChat:
    def __init__(self):
        self.files = {}
        self.refresh = 0
        self.last = ("", None)

    def read(self):
        if time.monotonic() >= self.refresh:
            self.refresh = time.monotonic()+15
            base = Path(os.environ["LOCALAPPDATA"])/"Packages"
            processes = {p.pid:p.create_time() for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in ("chatgpt.exe","codex.exe")}
            for folder in base.glob("OpenAI.Codex_*/LocalCache/Local/Codex/Logs"):
                for path in folder.glob("*/*/*/codex-desktop-*-t0-*.log"):
                    pid = int(path.name.split("-t0-")[0].split("-")[-1])
                    if pid in processes and path.stat().st_mtime >= processes[pid]:
                        self.files.setdefault(path,0)
        for path, offset in list(self.files.items()):
            try:
                if path.stat().st_size == offset:
                    continue
                with path.open("rb") as f:
                    f.seek(offset)
                    for line in f:
                        if not line.endswith(b"\n"):
                            break
                        self.files[path] += len(line)
                        if b"received browser sidebar owner sync" in line and b"ownerRoutePath=" in line:
                            stamp = line[:24].decode("ascii","ignore")
                            match = re.search(rb"ownerRoutePath=/local/([0-9a-f-]{36})",line)
                            if stamp >= self.last[0]:
                                self.last = stamp, match[1].decode() if match else ""
            except OSError:
                self.files.pop(path,None)
        return self.last[1]

class Logs:
    def __init__(self):
        self.view = OpenChat()
        self.counts = [0,0]
        self.offsets = {}
        self.states = {}
        self.totals = {}
        self.hidden = False
        self.tokens = 0
        self.latest = (0, "Idle", "")

    def scan(self, day):
        midnight = dt.datetime.combine(day, dt.time()).timestamp()
        selected = self.view.read()
        with closing(sqlite3.connect((HOME/"state_5.sqlite").as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            rows = db.execute("select rollout_path, name, id, source, updated_at_ms from threads where updated_at>=? or id=? order by updated_at_ms desc", (midnight,selected)).fetchall()
        private = {x.name for x in (ROOT/"private").glob("*")}
        def excluded(thread, source):
            return thread in private or any(i in source for i in private)
        self.counts = [0,0]
        if selected is None:
            main = next((r for r in rows if not r[3].startswith('{"subagent"')), None)
        else:
            main = next((r for r in rows if r[2]==selected), None)
        self.hidden = bool(selected in private or (main and excluded(main[2],main[3])))
        if selected is None and rows and excluded(rows[0][2],rows[0][3]):
            self.hidden = True
        self.latest = (0,"Idle","")
        self.tokens = 0
        for path, title, thread, source, updated in rows:
            if excluded(thread,source):
                continue
            self.thread = thread
            before = self.latest
            self.latest = self.states.get(thread,(0,"Idle",""))
            try:
                stat = os.stat(path)
                pos = self.offsets.get(path, 0)
                if stat.st_mtime < midnight or pos == stat.st_size:
                    continue
                with open(path, "rb") as f:
                    f.seek(pos)
                    for raw in f:
                        if not raw.endswith(b"\n"):
                            break
                        pos += len(raw)
                        if b'"token_usage_record"' not in raw[:160] and (pos < stat.st_size-2000000 or stat.st_mtime < time.time()-300):
                            continue
                        try:
                            self.event(json.loads(raw), day, title)
                        except (KeyError, ValueError, TypeError, AttributeError):
                            pass
                    self.offsets[path] = pos
            except OSError:
                continue
            finally:
                self.latest = (*self.latest[:2], title)
                self.states[thread] = self.latest
                self.latest = max(before,self.latest,key=lambda item:item[0]) if not source.startswith('{"subagent"') else before
                self.tokens += self.totals.get(thread,0)
                stamp, state, _ = self.states[thread]
                if time.time()-stamp < 300 and state not in ("Idle","Waiting for you"):
                    self.counts[int(source.startswith('{"subagent"'))] += 1

        if selected is not None and main is None:
            self.latest = (0,"Idle","")
        if main and not self.hidden:
            self.latest = self.states.get(main[2], (0,"Idle",main[1]))

    def event(self, row, day, title):
        stamp = dt.datetime.fromisoformat(row["timestamp"]).astimezone()
        if stamp.date() != day:
            return
        p = row["payload"]
        if row["type"] == "token_usage_record":
            self.totals[self.thread] = self.totals.get(self.thread,0) + int(p["usage"]["total_tokens"])
            return
        if row["type"] not in ("response_item","event_msg"):
            return
        kind = p.get("type","")
        if kind in ("task_complete","turn_aborted","turn_complete") or p.get("phase")=="final_answer":
            state = "Idle"
        elif kind in ("function_call","custom_tool_call"):
            state = "Waiting for you" if "request_user_input" in p.get("name","") else "Running tools"
        elif kind in ("task_started","user_message","function_call_output","custom_tool_call_output","reasoning","message"):
            state = "Thinking"
        else:
            return
        if stamp.timestamp() >= self.latest[0]:
            self.latest = stamp.timestamp(), state, title

    def card(self, now, seconds, titles=False):
        if self.hidden:
            return None
        stamp, state, title = self.latest
        if now-stamp > 300:
            state = "Idle"
        label = " ".join((title or "").split()) if titles else ""
        if len(label.encode("utf8")) > 115:
            label = label.encode("utf8")[:112].decode("utf8","ignore") + "…"
        base = "https://raw.githubusercontent.com/MridulNegi2005/codex-discord-presence/main/assets/"
        badge = {"Thinking":"thinking","Running tools":"tools","Waiting for you":"waiting","Idle":"idle"}[state]
        assets = dict(large_text="Codex", small_text=state,
                      large_image=base+"large.png", small_image=base.replace("/main/", "/f20ca3366401aad66c8da01f54d4e889bbb6cda8/")+badge+".png")
        mains, subs = self.counts
        total = mains + subs
        agents = f"{total} agent{'s' if total != 1 else ''} ({mains} main + {subs} sub)"
        return dict(assets=assets, details=f'Working in "{label}"' if label else "Working in Codex",
                    state=f"{short_tokens(self.tokens)} tokens today · {state} · {agents}",
                    timestamps={"start":int(now-seconds)})

class Discord:
    def __init__(self, index, client):
        self.f = open(r"\\.\pipe\discord-ipc-"+str(index),"r+b",buffering=0)
        try:
            self.user = self.send(0,dict(v=1,client_id=client))["data"]["user"]["username"]
        except Exception:
            self.f.close()
            raise

    def read(self,n):
        end = time.monotonic()+4
        data = b""
        import msvcrt
        while len(data)<n:
            if time.monotonic()>end:
                raise TimeoutError()
            available = win32pipe.PeekNamedPipe(msvcrt.get_osfhandle(self.f.fileno()),0)[1]
            if available:
                data += self.f.read(min(available,n-len(data)))
            else:
                time.sleep(.03)
        return data

    def send(self,op,obj):
        body = json.dumps(obj).encode()
        self.f.write(struct.pack("<II",op,len(body))+body)
        code,size = struct.unpack("<II",self.read(8))
        reply = json.loads(self.read(size))
        if code!=1 or reply.get("evt")=="ERROR":
            raise ValueError(reply.get("message") or str(reply.get("data")))
        return reply

    def publish(self,card):
        return self.send(1,dict(cmd="SET_ACTIVITY",args=dict(pid=os.getpid(),activity=card),nonce=str(uuid.uuid4())))

def connect(client, username=None):
    for i in range(10):
        try:
            d = Discord(i,client)
        except FileNotFoundError:
            continue
        except Exception as e:
            if username is None:
                print("Connection",i,e)
            continue
        if d.user==username or (username is None and input(f"Use Discord account @{d.user}? [y/N] ").lower()=="y"):
            return d
        d.f.close()
    raise RuntimeError("No matching Discord desktop account. Check the app ID and open Discord.")

def setup():
    import win32com.client
    print("Create Codex or Codexing at https://discord.com/developers/applications")
    client = input("New Application ID (digits only, never a secret): ").strip()
    if not client.isdecimal() or not 17<=len(client)<=20:
        raise ValueError("Invalid ID")
    d = connect(client)
    titles = input("Share latest active thread title publicly? May include prompt text. [y/N] ").lower()=="y"
    d.f.close()
    save(CONFIG,dict(client=client,user=d.user,titles=titles))
    link = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(START))
    link.TargetPath = str(Path(sys.executable).with_name("pythonw.exe"))
    link.Arguments = '"'+str(ROOT/"presence.py")+'"'
    link.WorkingDirectory = str(ROOT)
    link.Save()
    os.startfile(START)
    print("Started. Settings reload automatically. Startup shortcut:",START)

def running():
    for p in psutil.process_iter(["name","exe"]):
        if (p.info["name"] or "").lower()=="codex.exe" and "openai.codex_" in (p.info["exe"] or "").lower():
            return True
    return False

def main():
    lock = win32event.CreateMutex(None,False,"Local\\CodexDiscordDaily")
    if win32api.GetLastError()==183:
        return
    day = previous = cfg = d = last = None
    while CONFIG.exists():
        try:
            settings = json.loads(CONFIG.read_text())
            active = running()
            if d and (not active or settings!=cfg):
                old,d = d,None
                try:
                    old.publish(None)
                finally:
                    old.f.close()
            cfg = settings
            today = dt.date.today()
            if today!=day:
                stored = json.loads(CLOCK.read_text()) if CLOCK.exists() else {}
                seconds = stored.get("seconds",0) if stored.get("date")==str(today) else 0
                logs,day,previous = Logs(),today,None
            tick = time.monotonic()
            if active:
                logs.scan(day)
                if logs.hidden:
                    previous = None
                    if d:
                        old,d = d,None
                        try:
                            old.publish(None)
                        finally:
                            old.f.close()
                    save(ROOT/"status.json",dict(state="Private"))
                    time.sleep(3)
                    continue
                if previous is not None and tick-previous<30:
                    seconds += tick-previous
                previous = tick
                save(CLOCK,dict(date=str(day),seconds=seconds))
                if not d:
                    d = connect(cfg["client"],cfg["user"])
                    last = None
                card = logs.card(time.time(),seconds,cfg["titles"])
                if last!=card or tick-sent>=60:
                    reply = d.publish(card)
                    last,sent = card,tick
                    images=(reply.get("data") or {}).get("assets") or {}
                    save(ROOT/"status.json",dict(updated=str(dt.datetime.now()),state=card["state"],state_match=(reply.get("data") or {}).get("state")==card["state"],details_match=(reply.get("data") or {}).get("details")==card["details"],accepted=[k for k in ("large_image","small_image") if images.get(k)]))
                    if images and not (ROOT/"flat-verified.json").exists():
                        import urllib.request
                        checks={}
                        for key in ("large_image","small_image"):
                            value=images.get(key,"")
                            if value.startswith("mp:external/"):
                                try:
                                    with urllib.request.urlopen(urllib.request.Request("https://media.discordapp.net/"+value[3:],headers={"User-Agent":"CodexPresence/1.0"}),timeout=4) as f:
                                        data=f.read()
                                        if data.startswith(b"\x89PNG"):
                                            checks[key]=len(data)
                                except Exception:
                                    pass
                        if len(checks)==2:
                            save(ROOT/"flat-verified.json",checks)
            else:
                previous = None
        except Exception as e:
            if d:
                d.f.close()
                d = None
            (ROOT/"error.log").write_text(str(dt.datetime.now())+" "+type(e).__name__,encoding="utf8")
        time.sleep(4.5)
    if d:
        d.publish(None)
        d.f.close()

if __name__=="__main__":
    if "--setup" in sys.argv:
        setup()
    elif "--remove" in sys.argv:
        START.unlink(missing_ok=True)
        CONFIG.unlink(missing_ok=True)
    elif "--preview" in sys.argv:
        logs = Logs()
        logs.scan(dt.date.today())
        print("Codex running:",running(),logs.card(time.time(),0))
    else:
        main()

