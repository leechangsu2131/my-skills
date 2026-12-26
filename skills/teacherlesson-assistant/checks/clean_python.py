"""🧩 부품이 하나도 없는 파이썬(임시 venv)으로 수업 비서를 진짜로 켜 본다 — 새 PC·학교 PC 흉내(ISSUE-065). 1~2분.

    C:\\Python313\\python.exe checks/clean_python.py on    인터넷 있음: 스스로 깔고 켜지나, 두 번째는 바로 켜지나
    C:\\Python313\\python.exe checks/clean_python.py off   인터넷 없음: 그래도 켜지나
임시 데이터 폴더·빈 포트만 쓰고 지운다. 선생님 파이썬에는 깔지 않는다.
"""
import sys,os,urllib.error,subprocess,tempfile,pathlib,time,json,socket,urllib.request,shutil
mode=sys.argv[1]; SK=pathlib.Path(__file__).resolve().parents[1]; t=pathlib.Path(tempfile.mkdtemp(prefix='deps-'+mode+'-'))
subprocess.run([sys.executable,'-m','venv',str(t/'v')],check=True); py=str(t/'v/Scripts/python.exe')
s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close()
D=t/'data/teacherlesson-assistant'; D.mkdir(parents=True); (t/'e.env').write_text('')
c=json.loads((SK/'config.example.json').read_text(encoding='utf-8-sig')); c['port']=port; (D/'config.json').write_text(json.dumps(c,ensure_ascii=False),encoding='utf-8')
env={k:v for k,v in os.environ.items() if not k.upper().startswith('SUPABASE')}; env.update(MY_SKILLS_DATA_DIR=str(t/'data'),MY_SKILLS_ENV=str(t/'e.env'),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUNBUFFERED='1')
if mode=='off': env['PIP_INDEX_URL']='http://127.0.0.1:9/simple'; env['PIP_NO_CACHE_DIR']='1'
def get(p): return json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}{p}',timeout=5))
def post(p):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}{p}',b'{}',{'Content-Type':'application/json'}),timeout=8))
    except urllib.error.HTTPError as e: return json.loads(e.read())
def go(n,after=False):
    log=open(t/f'{n}.log','w+',encoding='utf-8'); a=time.time(); p=subprocess.Popen([py,'assistant_server.py','--supervise'],cwd=SK,env=env,stdout=log,stderr=log); up=None
    while time.time()-a<75 and up is None and p.poll() is None:
        try: get('/api/version'); up=time.time()-a
        except Exception: time.sleep(.2)
    o=post('/api/phone-share/start') if up else {}; post('/api/phone-share/stop') if up else 0
    print(f'[{mode}] {n}: 켜짐 {up and round(up,1)}초 · 휴대폰 사진 QR {bool(o.get("qr_data_url"))} {o.get("message","")}')
    print('   ', [l for l in open(t/f'{n}.log',encoding='utf-8').read().splitlines() if '부품' in l or 'Traceback' in l or 'Error' in l])
    subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True); log.close(); time.sleep(1)
try:
    go('처음'); go('두번째')
    if (D/'deps.log').exists(): print('   deps.log 끝:',(D/'deps.log').read_text(encoding='utf-8').strip().splitlines()[-2:])
finally: shutil.rmtree(t,ignore_errors=True)
