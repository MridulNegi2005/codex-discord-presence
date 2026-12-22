import presence as p,threading,win32file,win32pipe,json,struct,tempfile
pipe=win32pipe.CreateNamedPipe(r"\\.\pipe\discord-ipc-mock",3,0,1,65536,65536,0,None)
def server():
    win32pipe.ConnectNamedPipe(pipe,None)
    for i in range(3):
        raw=win32file.ReadFile(pipe,65536)[1]
        msg=json.loads(raw[8:])
        if i==1: assert msg["args"]["activity"]["timestamps"]["start"]==940
        if i==2: assert msg["args"]["activity"] is None
        b=json.dumps(dict(data=dict(user=dict(username="test")))).encode()
        win32file.WriteFile(pipe,struct.pack("<II",1,len(b))+b)
t=threading.Thread(target=server,daemon=True)
t.start()
d=p.Discord("mock","123")
assert d.user=="test"
d.publish(p.Logs().card(1000,60))
d.publish(None)
d.f.close()
print("mock ok")
with tempfile.TemporaryDirectory(dir="work") as tmp:
    p.CONFIG=p.Path(tmp)/'settings.json'
    p.CLOCK=p.Path(tmp)/'today.json'
    p.save(p.CONFIG,dict(client="mock",user="test",titles=False))
    p.save(p.CLOCK,dict(date=str(p.dt.date.today()),seconds=60))
    p.running=lambda:True
    p.Logs.scan=lambda *args:None
    p.connect=lambda *args:None
    p.ROOT=p.Path(tmp)
    p.time.sleep=lambda n:p.CONFIG.unlink()
    p.main()
    assert json.loads(p.CLOCK.read_text())["seconds"]==60
    print("resume ok")
