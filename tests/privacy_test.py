import presence as p, privacy as q, tempfile,os,uuid,json,sqlite3,datetime as dt
with tempfile.TemporaryDirectory(dir='work') as tmp:
    p.ROOT=p.HOME=p.Path(tmp).resolve()
    q.__file__=str(p.ROOT/'privacy.py')
    db=sqlite3.connect(p.ROOT/'state_5.sqlite')
    db.execute('create table threads(rollout_path,name,id,source,updated_at_ms,updated_at,archived)')
    ids=[]
    for i in (1,2):
        tid=str(uuid.uuid4())
        ids.append(tid)
        path=p.ROOT/tid
        stamp=dt.datetime.now().astimezone()
        path.write_text(''.join(json.dumps(dict(timestamp=stamp.isoformat(),type=k,payload=dict(type='message',usage=dict(total_tokens=i))))+'\n' for k in ['token_usage_record','response_item']))
        db.execute('insert into threads values(?,?,?,?,?,?,0)',(str(path),'title'+str(i),tid,'vscode',i,stamp.timestamp()))
    db.commit()
    logs=p.Logs()
    def check(total,hidden):
        logs.scan(dt.date.today())
        assert logs.tokens==total and logs.hidden==hidden,(logs.tokens,logs.hidden)
        card=logs.card(stamp.timestamp(),60,True)
        if hidden: assert card is None
        else: assert card['details']=='Working in "title2"'
    check(3,False)
    os.environ['CODEX_THREAD_ID']=ids[1]
    q.command('on')
    check(1,True)
    assert logs.latest[2]=='title1'
    logs=p.Logs()
    check(1,True)
    q.command('off')
    check(3,False)
    os.environ['CODEX_THREAD_ID']=ids[0]
    q.command('on')
    check(2,False)
    db.close()
    print('privacy tests passed')
