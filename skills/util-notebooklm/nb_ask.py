"""NotebookLM 에 새 대화로 질문하고 답과 인용 출처를 저장한다."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from nb_upload import (
    PORTS, CDP, _account, _account_matches, _account_value, _close_target,
    _go_to_title, _json_url, _new_background_tab, _wait_page,
)


def _js_json(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _new_chat(client: CDP) -> None:
    """기존 대화는 보존하고 NotebookLM 의 새 대화 단추만 누른다."""
    found = client.js("""(() => {
      const xs=[...document.querySelectorAll('button,[role=button]')];
      const b=xs.find(x=>/새 대화|새 채팅|new chat|new conversation/i.test((x.innerText||'')+' '+(x.getAttribute('aria-label')||'')+' '+(x.getAttribute('mattooltip')||'')));
      if(!b) return false; b.click(); return true;
    })()""")
    if not found:
        labels = client.js("""[...document.querySelectorAll('button,[role=button]')]
          .map(x=>(x.getAttribute('aria-label')||x.getAttribute('title')||x.innerText||'').trim())
          .filter(Boolean).slice(-35)""") or []
        summary = ", ".join(str(x).replace("\n", " ")[:60] for x in labels)
        raise RuntimeError(f"새 대화 단추를 찾지 못했습니다. 기존 대화는 보존하고 멈췄습니다. 화면 단추: {summary}")
    for _ in range(20):
        state = client.js("""(() => ({
          inputs:[...document.querySelectorAll('textarea,[contenteditable=true],[role=textbox]')]
            .filter(x=>x.getBoundingClientRect().width>0 && !x.disabled),
          messages:[...document.querySelectorAll('[data-message-author-role],.chat-message')]
            .filter(x=>(x.innerText||'').trim()).length
        }))()""") or {}
        if state.get('inputs') and state.get('messages', 0) == 0:
            return
        time.sleep(.5)
    raise RuntimeError("새 대화가 열렸는지 확인하지 못했습니다. 기존 대화는 삭제하지 않았습니다.")


def _input_value(client: CDP) -> str:
    return client.js("""(() => {const x=[...document.querySelectorAll('textarea,[contenteditable=true],[role=textbox]')]
      .filter(e=>e.getBoundingClientRect().width>0 && !e.disabled).at(-1);
      return x ? (x.value ?? x.innerText ?? '') : null})()""")


def _send_question(client: CDP, question: str) -> str:
    _new_chat(client)
    set_result = client.js("""(q => {const x=[...document.querySelectorAll('textarea,[contenteditable=true],[role=textbox]')]
      .filter(e=>e.getBoundingClientRect().width>0 && !e.disabled).at(-1); if(!x)return false;
      if('value' in x){const p=Object.getPrototypeOf(x),d=Object.getOwnPropertyDescriptor(p,'value');
        if(d&&d.set)d.set.call(x,q);else x.value=q; x.dispatchEvent(new Event('input',{bubbles:true}));}
      else {x.innerText=q; x.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:q}));} return true;
    })(""" + _js_json(question) + ")")
    if not set_result or _input_value(client) != question:
        raise RuntimeError("물음 전체가 입력칸에 그대로 들어간 것을 확인하지 못했습니다. 보내지 않았습니다.")
    sent = client.js("""(() => {const x=[...document.querySelectorAll('button')].find(b=>
      /send|보내기|전송/i.test((b.getAttribute('aria-label')||'')+' '+(b.innerText||'')) && !b.disabled);
      if(!x)return false; x.click(); return true})()""")
    if not sent:
        raise RuntimeError("보내기 단추를 찾지 못했습니다. 질문은 전송하지 않았습니다.")
    deadline = time.monotonic() + 240
    last = None; stable = 0
    while time.monotonic() < deadline:
        snap = client.js("""(() => {
          const stop=[...document.querySelectorAll('button,[role=button]')].some(b=>
            /stop|중지|생성 중|답변 중/i.test((b.getAttribute('aria-label')||'')+' '+(b.innerText||'')));
          const send=[...document.querySelectorAll('button')].find(b=>/send|보내기|전송/i.test((b.getAttribute('aria-label')||'')+' '+(b.innerText||'')));
          const xs=[...document.querySelectorAll('[data-message-author-role="assistant"],.chat-message,[class*="response-container"]')]
            .filter(e=>(e.innerText||'').trim());
          const last=xs.at(-1); return {stop,sendEnabled:!!send&&!send.disabled,text:last?.innerText||'',
            progress:!!document.querySelector('mat-spinner,[role=progressbar],.generating')};
        })()""") or {}
        current = snap.get('text','').strip()
        failure = client.js("""(() => [...document.querySelectorAll('[role=alert],mat-snack-bar-container,.error-message')]
          .map(e=>(e.innerText||'').trim()).filter(Boolean).join('\\n'))()""") or ''
        bad = re.compile(r"quota exceeded|limit reached|too many requests|try again later|rate limit exceeded|요청 한도에 도달|사용량 한도에 도달|일일 한도에 도달|할당량 초과|오류가 발생|문제가 발생",re.I)
        if bad.search(failure) or (current and bad.search(current) and len(current)<1200):
            raise RuntimeError((failure or current).strip())
        if current and current == last and snap.get('sendEnabled') and not snap.get('stop') and not snap.get('progress'):
            stable += 1
        else: stable = 0
        if stable >= 3: return current
        last = current
        time.sleep(1)
    raise RuntimeError("NotebookLM 답이 끝났는지 확인하지 못했습니다. 답으로 저장하지 않았습니다.")


def _citations(client: CDP, answer: str) -> list[dict]:
    rows = client.js("""(() => {
      const out=[], seen=new Set();
      for(const e of document.querySelectorAll('[data-citation-index],[data-source-id],[aria-label*="citation" i],[aria-label*="인용"]')){
        const text=(e.innerText||e.getAttribute('aria-label')||'').trim();
        const n=e.getAttribute('data-citation-index')||((text.match(/\\d+/)||[])[0]||'');
        if(!n || seen.has(n))continue; seen.add(n);
        const source=e.getAttribute('data-source-title')||e.getAttribute('title')||e.getAttribute('aria-label')||'';
        out.push({number:n,source_name:source,quoted_text:(e.innerText||'').trim()||null});
      } return out;
    })()""") or []
    seen={str(row.get('number')) for row in rows}
    for number in re.findall(r"\[(\d{1,2})\]",answer):
        if number not in seen:
            rows.append({'number':number,'source_name':None,'quoted_text':None})
            seen.add(number)
    return rows


def ask(title: str, account_env: str, question_files: list[Path], out: Path) -> list[Path]:
    repo = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repo / 'skills' / '_shared'))
    from skill_env import load_env
    load_env()
    expected = _account_value(account_env)
    if not expected:
        raise RuntimeError(f"계정 설정이 비었습니다: {account_env}")
    opened=[]
    with ThreadPoolExecutor(max_workers=32) as pool:
        futures={pool.submit(_json_url,port,'version'):port for port in PORTS}
        for future in as_completed(futures):
            try: future.result(); opened.append(futures[future])
            except Exception: pass
    opened.sort()
    chosen=None
    for port in opened:
        target=client=None
        try:
            target,client=_new_background_tab(port); _wait_page(client)
            if _account_matches(_account(client),expected):
                chosen=(port,target,client); break
            client.close(); _close_target(port,target)
        except Exception:
            if client:
                try: client.close()
                except Exception: pass
            if target:
                try: _close_target(port,target)
                except Exception: pass
    if not chosen: raise RuntimeError("계정이 일치하는 NotebookLM 창을 찾지 못했습니다.")
    port,target,client=chosen; out.mkdir(parents=True,exist_ok=True); paths=[]
    try:
        _wait_page(client)
        url,_=_go_to_title(client,title)
        if not url: raise RuntimeError(f"노트북 '{title}'을 찾지 못했습니다.")
        for i,path in enumerate(question_files,1):
            question=path.read_text(encoding='utf-8-sig')
            answer=_send_question(client,question)
            record={'title':title,'url':url,'question':question,'answer':answer,'citations':_citations(client,answer)}
            stem=f'{i:02d}'
            (out/f'{stem}.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            lines=[f'# 물음 {i}', '', '## 물음', question, '', '## 답', answer, '', '## 인용 출처']
            for c in record['citations']:
                lines.append(f"- [{c['number']}] 소스: {c.get('source_name') or '읽을 수 없음'} · 원문: {c.get('quoted_text') or '읽을 수 없음'}")
            (out/f'{stem}.md').write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
            paths.extend([out/f'{stem}.md',out/f'{stem}.json'])
        return paths
    finally:
        client.close()
        try: _close_target(port,target)
        except Exception: pass


def main(argv=None) -> int:
    for s in (sys.stdout,sys.stderr):
        if hasattr(s,'reconfigure'): s.reconfigure(encoding='utf-8',errors='replace')
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--title',required=True); p.add_argument('--account-env',required=True)
    p.add_argument('--question-file',action='append',required=True,type=Path); p.add_argument('--out',required=True,type=Path)
    a=p.parse_args(argv)
    try:
        ask(a.title,a.account_env,a.question_file,a.out); print(f'질문 {len(a.question_file)}개 답을 저장했습니다: {a.out}'); return 0
    except (OSError,RuntimeError,ValueError) as e: print(f'멈춤: {e}',file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
