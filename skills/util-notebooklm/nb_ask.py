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


def _question_key(text: str) -> str:
    """화면은 `1)`·`-` 를 목록 모양으로 바꿔 보여 준다. 목록 표시와 띄어쓰기를 빼고 견준다."""
    lines = [re.sub(r'^\s*(?:\d+[.)]|[-*•])\s+', '', line) for line in text.splitlines()]
    return re.sub(r'\s+', '', ''.join(lines))


def _chat_state(client: CDP) -> dict:
    """NotebookLM 의 실제 사용자 질문·답 컨테이너를 읽는다."""
    return client.js("""(() => {
      const text=e=>(e?.innerText||'').trim();
      const users=[...document.querySelectorAll('.from-user-container .message-text-content')]
        .map(text).filter(Boolean);
      const pairs=[...document.querySelectorAll('.chat-message-pair')];
      const answers=pairs.map(p=>p.querySelector('.to-user-message-inner-content .message-text-content'))
        .map(e=>{if(!e)return '';const copy=e.cloneNode(true);copy.querySelectorAll('.thinking-chain').forEach(x=>x.remove());return text(copy)})
        .filter(Boolean);
      const stop=[...document.querySelectorAll('button,[role=button]')].some(b=>
        /생성 중지|stop generating/i.test((b.getAttribute('aria-label')||'')+' '+text(b)));
      return {users,answers,stop,hasInput:!!document.querySelector('textarea.query-box-input')};
    })()""") or {}


def _wait_for_empty_chat(client: CDP) -> bool:
    for _ in range(30):
        state = _chat_state(client)
        if not state.get('users') and not state.get('answers'):
            return True
        time.sleep(.5)
    return False


def _new_chat(client: CDP, owned_questions: list[str] | None = None) -> None:
    """빈 채팅은 그대로 쓴다. 삭제만 가능한 화면에서는 이번 실행의 질문만 지운다."""
    owned = {_question_key(q) for q in owned_questions or []}
    state = _chat_state(client)
    if not state.get('users') and not state.get('answers'):
        if state.get('hasInput'):
            return
        raise RuntimeError("새 채팅 입력칸을 찾지 못했습니다. 기존 상태는 바꾸지 않았습니다.")

    opened = client.js("""(() => {
      const b=[...document.querySelectorAll('button,[role=button]')].find(x=>
        /새 대화|새 채팅|new chat|new conversation/i.test((x.innerText||'')+' '+(x.getAttribute('aria-label')||'')+' '+(x.getAttribute('mattooltip')||'')));
      if(!b)return false;b.click();return true;
    })()""")
    if opened:
        if _wait_for_empty_chat(client):
            return
        raise RuntimeError("새 채팅 뒤 빈 대화인지 확인하지 못했습니다.")

    users = state.get('users', [])
    if not users or any(_question_key(question) not in owned for question in users):
        raise RuntimeError("새 채팅 메뉴가 없고 이번 실행의 물음이 아닌 대화가 있어 보존하고 멈췄습니다.")
    if len(state.get('answers', [])) < len(users):
        raise RuntimeError("이번 실행의 기존 물음에 저장할 답이 없어 대화를 지우지 않았습니다.")

    menu_open = client.js("""(() => {const b=document.querySelector('button[aria-label="노트북 구성"]');if(!b)return false;b.click();return true})()""")
    if not menu_open:
        raise RuntimeError("기존 대화는 이번 실행의 물음이지만 기록 메뉴를 열지 못해 보존했습니다.")
    item = client.js("""(() => {const b=[...document.querySelectorAll('[role=menuitem]')].find(x=>/채팅 기록 삭제|delete chat history/i.test(x.innerText||''));return b?{disabled:!!b.disabled,ariaDisabled:b.getAttribute('aria-disabled'),text:(b.innerText||'').trim()}:null})()""")
    if not item or item.get('disabled') or item.get('ariaDisabled') == 'true':
        raise RuntimeError("새 채팅은 없고 채팅 기록 삭제를 쓸 수 없어 기존 대화를 보존했습니다.")
    clicked = client.js("""(() => {const b=[...document.querySelectorAll('[role=menuitem]')].find(x=>/채팅 기록 삭제|delete chat history/i.test(x.innerText||''));if(!b||b.disabled)return false;b.click();return true})()""")
    if not clicked:
        raise RuntimeError("채팅 기록 삭제를 누르지 못했습니다. 기존 대화는 보존했습니다.")
    for _ in range(20):
        dialog = client.js("""(() => [...document.querySelectorAll('[role=dialog]')].filter(e=>(e.innerText||'').trim()).map(e=>({text:(e.innerText||'').trim(),buttons:[...e.querySelectorAll('button')].map(b=>({text:(b.innerText||'').trim(),aria:b.getAttribute('aria-label')}))})))()""") or []
        if not dialog:
            break
        confirmation = client.js("""(() => {const d=[...document.querySelectorAll('[role=dialog]')].at(-1);if(!d)return false;const b=[...d.querySelectorAll('button')].find(x=>/삭제|delete|clear/i.test((x.innerText||'')+' '+(x.getAttribute('aria-label')||''))&&!/취소|cancel/i.test((x.innerText||'')+' '+(x.getAttribute('aria-label')||'')));if(!b)return false;b.click();return true})()""")
        if not confirmation:
            raise RuntimeError("대화 삭제 확인창을 읽지 못해 대화를 보존했습니다.")
        break
    if not _wait_for_empty_chat(client):
        raise RuntimeError("이번 실행 대화를 지운 뒤 빈 채팅인지 확인하지 못했습니다.")


def _input_value(client: CDP) -> str:
    return client.js("""(() => {const x=document.querySelector('textarea.query-box-input');
      return x && x.getBoundingClientRect().width>0 && !x.disabled ? x.value : null})()""")


def _turn_snapshot(client: CDP) -> dict:
    return client.js(r"""(() => {const pair=[...document.querySelectorAll('.chat-message-pair')].at(-1);if(!pair)return {};
      const q=pair.querySelector('.from-user-container .message-text-content');
      const a=pair.querySelector('.to-user-message-inner-content .message-text-content');
      if(!a)return {question:(q?.innerText||'').trim(),answer:''};
      const copy=a.cloneNode(true);copy.querySelectorAll('.thinking-chain,[aria-hidden="true"],.material-icons,.mat-icon').forEach(x=>x.remove());
      const blocks=new Set(['P','DIV','LI','UL','OL','H1','H2','H3','H4','BLOCKQUOTE','PRE']);
      const render=(node)=>{if(node.nodeType===Node.TEXT_NODE)return node.nodeValue||'';if(node.nodeType!==Node.ELEMENT_NODE)return '';
        if(node.matches('button.citation-marker')){const label=node.querySelector('span[aria-label]')?.getAttribute('aria-label')||'';const m=label.match(/^\s*(\d+)\s*:/);return m?'['+m[1]+']':'';}
        const parts=[...node.childNodes].map(render);let value=parts.join('');return blocks.has(node.tagName)?'\n'+value.trim()+'\n':value;};
      const answer=render(copy).replace(/[ \t]+\n/g,'\n').replace(/\n[ \t]+/g,'\n').replace(/\n{3,}/g,'\n\n').trim();
      const citations=[...a.querySelectorAll('button.citation-marker')].map(b=>{
        const span=b.querySelector('span[aria-label]');const label=span?.getAttribute('aria-label')||'';
        const m=label.match(/^\s*(\d+)\s*:\s*(.*)$/);
        return m?{number:m[1],source_name:m[2].trim(),quoted_text:null}:null;
      }).filter(Boolean);
      return {question:(q?.innerText||'').trim(),answer,citations,
        generating:[...document.querySelectorAll('button,[role=button]')].some(b=>/생성 중지|stop generating/i.test((b.getAttribute('aria-label')||'')+' '+(b.innerText||'')))}
    })()""") or {}


def _send_question(client: CDP, question: str, owned_questions: list[str] | None = None) -> str:
    state = _chat_state(client)
    if state.get('users') and _question_key(state['users'][-1]) == _question_key(question):
        # An interrupted process may have sent this exact question. Reuse its completed answer.
        return _wait_answer(client, question)
    _new_chat(client, owned_questions)
    set_result = client.js("""((q) => {const x=document.querySelector('textarea.query-box-input'); if(!x)return false;
      if('value' in x){const p=Object.getPrototypeOf(x),d=Object.getOwnPropertyDescriptor(p,'value');
        if(d&&d.set)d.set.call(x,q);else x.value=q; x.dispatchEvent(new Event('input',{bubbles:true}));}
      else {x.innerText=q; x.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:q}));} return true;
    })(""" + _js_json(question) + ")")
    if not set_result or _input_value(client) != question:
        raise RuntimeError("물음 전체가 입력칸에 그대로 들어간 것을 확인하지 못했습니다. 보내지 않았습니다.")
    sent = client.js("""(() => {const x=[...document.querySelectorAll('button')].find(b=>
      (b.getAttribute('aria-label')==='제출'||(b.innerText||'').includes('arrow_upward')) && !b.disabled);
      if(!x)return false; x.click(); return true})()""")
    if not sent:
        raise RuntimeError("보내기 단추를 찾지 못했습니다. 질문은 전송하지 않았습니다.")
    return _wait_answer(client, question)


def _wait_answer(client: CDP, question: str) -> str:
    deadline = time.monotonic() + 600
    last = None; stable = 0
    while time.monotonic() < deadline:
        snap = _turn_snapshot(client)
        current = snap.get('answer','').strip() if _question_key(snap.get('question') or '') == _question_key(question) else ''
        failure = client.js("""(() => [...document.querySelectorAll('[role=alert],mat-snack-bar-container,.error-message')]
          .map(e=>(e.innerText||'').trim()).filter(Boolean).join('\\n'))()""") or ''
        bad = re.compile(r"quota exceeded|limit reached|too many requests|try again later|rate limit exceeded|요청 한도에 도달|사용량 한도에 도달|일일 한도에 도달|할당량 초과|오류가 발생|문제가 발생",re.I)
        if bad.search(failure) or (current and bad.search(current) and len(current)<1200):
            raise RuntimeError((failure or current).strip())
        if current and current == last and not snap.get('generating'):
            stable += 1
        else: stable = 0
        if stable >= 3: return current
        last = current
        time.sleep(1)
    raise RuntimeError("NotebookLM 답이 끝났는지 확인하지 못했습니다. 답으로 저장하지 않았습니다.")


def _citations(client: CDP, answer: str) -> list[dict]:
    rows = _turn_snapshot(client).get('citations', [])
    unique = []
    seen = set()
    for row in rows:
        number = str(row.get('number') or '')
        if number and number not in seen:
            unique.append(row)
            seen.add(number)
    rows = unique
    seen={str(row.get('number')) for row in rows}
    for number in re.findall(r"\[(\d{1,2})\]",answer):
        if number not in seen:
            rows.append({'number':number,'source_name':None,'quoted_text':None})
            seen.add(number)
    return rows


def ask(title: str, account_env: str, question_files: list[Path], out: Path,
        owned_question_files: list[Path] | None = None) -> list[Path]:
    repo = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repo / 'skills' / '_shared'))
    from skill_env import load_env
    load_env(skill='util-notebooklm')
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
        owned_questions = [path.read_text(encoding='utf-8-sig') for path in (owned_question_files or [])]
        for i,path in enumerate(question_files,1):
            question=path.read_text(encoding='utf-8-sig')
            answer=_send_question(client,question,owned_questions)
            record={'title':title,'url':url,'question':question,'answer':answer,'citations':_citations(client,answer)}
            stem=path.stem or f'{i:02d}'
            if (out/f'{stem}.json').exists() or (out/f'{stem}.md').exists():
                raise RuntimeError(f"결과 파일이 이미 있어 덮어쓰지 않습니다: {stem}")
            (out/f'{stem}.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            lines=[f'# {stem}', '', '## 물음', question, '', '## 답', answer, '', '## 인용 출처']
            for c in record['citations']:
                lines.append(f"- [{c['number']}] 소스: {c.get('source_name') or '읽을 수 없음'} · 원문: {c.get('quoted_text') or '읽을 수 없음'}")
            (out/f'{stem}.md').write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
            paths.extend([out/f'{stem}.md',out/f'{stem}.json'])
            owned_questions.append(question)
        return paths
    finally:
        client.close()
        try: _close_target(port,target)
        except Exception: pass


def main(argv=None) -> int:
    for s in (sys.stdout,sys.stderr):
        if hasattr(s,'reconfigure'): s.reconfigure(encoding='utf-8',errors='replace')
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--title',required=True); p.add_argument('--account-env',required=True)
    p.add_argument('--question-file',action='append',required=True,type=Path); p.add_argument('--owned-question-file',action='append',default=[],type=Path)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args(argv)
    try:
        ask(a.title,a.account_env,a.question_file,a.out,a.owned_question_file); print(f'질문 {len(a.question_file)}개 답을 저장했습니다: {a.out}'); return 0
    except (OSError,RuntimeError,ValueError) as e: print(f'멈춤: {e}',file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
