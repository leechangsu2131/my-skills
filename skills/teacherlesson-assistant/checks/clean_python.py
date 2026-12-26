"""🧩 부품이 하나도 없는 파이썬(임시 venv)으로 수업 비서를 진짜로 켜 본다 — 새 PC·학교 PC 흉내(ISSUE-065). 1~2분.

    C:\\Python313\\python.exe checks/clean_python.py on    인터넷 있음: 스스로 깔고 켜지나, 두 번째는 바로 켜지나
    C:\\Python313\\python.exe checks/clean_python.py off   인터넷 없음: 그래도 켜지나
임시 데이터 폴더·빈 포트만 쓰고 지운다. 선생님 파이썬에는 깔지 않는다.
"""
import sys,os,urllib.error,urllib.parse,subprocess,tempfile,pathlib,time,json,socket,urllib.request,shutil
mode=sys.argv[1]; SK=pathlib.Path(__file__).resolve().parents[1]; t=pathlib.Path(tempfile.mkdtemp(prefix='deps-'+mode+'-'))
subprocess.run([sys.executable,'-m','venv',str(t/'v')],check=True); py=str(t/'v/Scripts/python.exe')
s=socket.socket(); s.bind(('127.0.0.1',0)); port=s.getsockname()[1]; s.close()
D=t/'data/teacherlesson-assistant'; D.mkdir(parents=True); (t/'e.env').write_text('')
c=json.loads((SK/'config.example.json').read_text(encoding='utf-8-sig')); c['port']=port; (D/'config.json').write_text(json.dumps(c,ensure_ascii=False),encoding='utf-8')
env={k:v for k,v in os.environ.items() if not k.upper().startswith('SUPABASE')}; env.update(MY_SKILLS_DATA_DIR=str(t/'data'),MY_SKILLS_ENV=str(t/'e.env'),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUNBUFFERED='1')
if mode=='off': env['PIP_INDEX_URL']='http://127.0.0.1:9/simple'; env['PIP_NO_CACHE_DIR']='1'
# 소리 도구(ffmpeg)를 PATH 에서 뺀다 — 학교 PC 처럼. 녹음 하나는 미리 만들어 둔다
def make_rec():
    sys.path.insert(0,str(SK)); import audio_export
    f=D/'sessions/2026-12-21/3교시_국어_101500.webm'; f.parent.mkdir(parents=True)
    subprocess.run([audio_export.find_ffmpeg({}),'-v','error','-f','lavfi','-i','sine=440:duration=2','-c:a','libopus',str(f)],check=True); os.utime(f,(time.time()-3600,)*2)
def mp3():
    try: r=urllib.request.urlopen(f'http://127.0.0.1:{port}/api/recording-export/2026-12-21/'+urllib.parse.quote('3교시_국어_101500.webm'),timeout=30).read(); return f'{len(r)}바이트' if r[:3]==b'ID3' or r[0]==255 else '이상한 파일'
    except urllib.error.HTTPError as e: return json.loads(e.read())['message']
make_rec()
env['PATH']=os.pathsep.join(x for x in os.environ['PATH'].split(os.pathsep) if not (pathlib.Path(x)/'ffmpeg.exe').is_file())
def get(p): return json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}{p}',timeout=5))
def post(p):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}{p}',b'{}',{'Content-Type':'application/json'}),timeout=8))
    except urllib.error.HTTPError as e: return json.loads(e.read())
def go(n,after=False):
    log=open(t/f'{n}.log','w+',encoding='utf-8'); a=time.time(); p=subprocess.Popen([py,'assistant_server.py','--supervise'],cwd=SK,env=env,stdout=log,stderr=log); up=None
    while time.time()-a<100 and up is None and p.poll() is None:
        try: get('/api/version'); up=time.time()-a
        except Exception: time.sleep(.2)
    o=post('/api/phone-share/start') if up else {}; post('/api/phone-share/stop') if up else 0
    m=mp3() if up else ''
    print(f'[{mode}] {n}: 켜짐 {up and round(up,1)}초 · 휴대폰 사진 QR {bool(o.get("qr_data_url"))} {o.get("message","")} · MP3 {m}')
    print('   ', [l for l in open(t/f'{n}.log',encoding='utf-8').read().splitlines() if '부품' in l or 'Traceback' in l or 'Error' in l])
    subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True); log.close(); time.sleep(1)
try:
    go('처음'); go('두번째')
    if (D/'deps.log').exists(): print('   deps.log 끝:',(D/'deps.log').read_text(encoding='utf-8').strip().splitlines()[-2:])
finally: shutil.rmtree(t,ignore_errors=True)
