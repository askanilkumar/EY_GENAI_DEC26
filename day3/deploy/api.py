"""Meridian Financial Statement Analyzer — the capstone #2 team of agents as a web API.

Same code on your VM and on Kubernetes:
    local:  python -m uvicorn --app-dir day3/deploy api:app --port 8600
    AKS:    the Docker image runs the same command (see Dockerfile, k8s.yaml)

    GET  /health                      → {"status": "ok", "env": "aks", "pod": "...", "version": "v1"}
    POST /analyze  {"question", "user"} → done (answer) OR needs_approval (thread_id + draft)
    POST /approve  {"thread_id", "approved", "by", "note"} → resumes the paused run → final answer
"""
import os
import socket
import sys
import time
import uuid
from pathlib import Path

DAY3 = Path(__file__).resolve().parents[1]
for p in (str(DAY3.parent), str(DAY3), str(DAY3 / "capstone")):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI, HTTPException            # noqa: E402
from fastapi.responses import HTMLResponse             # noqa: E402
from langgraph.types import Command                    # noqa: E402
from pydantic import BaseModel                         # noqa: E402

from agentkit.obs import lf_config, lf_flush           # noqa: E402
from agentkit.runner import run_graph                  # noqa: E402
from harness import load_kit                           # noqa: E402

ENV, POD, VERSION = os.getenv("DEPLOY_ENV", "local"), socket.gethostname(), os.getenv("APP_VERSION", "v1")
MOD, _ = load_kit("p2_fin_statements")
# Production policy, owned by the platform team: red-flag reports always need a senior analyst.
# (In your capstone you put this same rule inside needs_review() — TODO 2.)
_kit_rule = MOD.needs_review
MOD.needs_review = lambda s: _kit_rule(s) or s.get("intent", {}).get("task") == "red_flags"
GRAPH = MOD.build_graph()            # InMemorySaver: fine with sticky sessions; in real prod use PostgresSaver
app = FastAPI(title="Meridian Financial Statement Analyzer", version=VERSION)


class AskIn(BaseModel):
    question: str
    user: str = "anonymous"


class DecisionIn(BaseModel):
    thread_id: str
    approved: bool
    by: str = "reviewer"
    note: str = ""


def _reply(final, pauses, tid, t0):
    base = {"thread_id": tid, "pod": POD, "env": ENV, "version": VERSION, "ms": int((time.perf_counter() - t0) * 1000)}
    if pauses and not final.get("decision"):
        return {"status": "needs_approval", "draft": pauses[-1].get("answer", ""), "flags": pauses[-1].get("flags", []), **base}
    return {"status": "done", "answer": final.get("answer", ""), "route": final.get("route"),
            "tools": final.get("tools_used", []), "agents": [f["agent"] for f in final.get("findings", [])], **base}


@app.get("/health")
def health():
    return {"status": "ok", "env": ENV, "pod": POD, "version": VERSION}


# ─────────────────────────── a tiny web chat, served by the app itself ───────────────────────────
# Opening http://<the cluster URL>/ shows this page. No external files, so no CDN or https needed.
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Meridian Credit Analyzer</title>
<style>
 :root{--bg:#0b1220;--card:#121b2e;--line:#243247;--ink:#e8edf6;--mut:#90a0b8;--gold:#ffe600;--blue:#2f6df6;--green:#1f9d57;--red:#d84a4a}
 *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,Segoe UI,Roboto,Arial,sans-serif}
 header{background:#07101f;border-bottom:3px solid var(--gold);padding:14px 20px;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
 header h1{font-size:18px;margin:0;font-weight:700} header .sub{color:var(--mut);font-size:13px}
 #badge{margin-left:auto;font-size:12px;color:var(--mut);background:#0d1830;border:1px solid var(--line);border-radius:20px;padding:5px 12px}
 #badge b{color:var(--gold)}
 main{max-width:860px;margin:0 auto;padding:18px}
 .samples{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}
 .samples button{background:#0d1830;border:1px solid var(--line);color:var(--mut);border-radius:16px;padding:7px 12px;font-size:12.5px;cursor:pointer}
 .samples button:hover{color:var(--ink);border-color:var(--blue)}
 #chat{display:flex;flex-direction:column;gap:12px;min-height:40px;margin-bottom:16px}
 .row{display:flex} .row.me{justify-content:flex-end}
 .bub{max-width:82%;padding:11px 14px;border-radius:14px;white-space:pre-wrap;word-wrap:break-word}
 .me .bub{background:var(--blue);color:#fff;border-bottom-right-radius:4px}
 .bot .bub{background:var(--card);border:1px solid var(--line);border-bottom-left-radius:4px}
 .bot .bub table{border-collapse:collapse;margin:6px 0;font-size:13px} .bot .bub td,.bot .bub th{border:1px solid var(--line);padding:4px 8px}
 .meta{color:var(--mut);font-size:11.5px;margin-top:7px}
 .meta b{color:var(--gold)}
 .appr{margin-top:10px;background:#161f12;border:1px solid #3a5a2a;border-radius:10px;padding:10px}
 .appr .t{color:#cfe8b8;font-size:12.5px;margin-bottom:8px}
 .appr button{border:0;border-radius:8px;padding:7px 16px;font-size:13px;cursor:pointer;margin-right:8px;color:#fff}
 .ok{background:var(--green)} .no{background:var(--red)}
 .flags{color:#ffd27a;font-size:12px;margin-top:6px}
 form{display:flex;gap:10px} input{flex:1;background:#0d1830;border:1px solid var(--line);color:var(--ink);border-radius:10px;padding:12px 14px;font-size:15px}
 input:focus{outline:0;border-color:var(--blue)} .send{background:var(--gold);color:#07101f;font-weight:700;border:0;border-radius:10px;padding:0 20px;cursor:pointer}
 .send:disabled{opacity:.5;cursor:default} .dots{color:var(--mut);font-style:italic}
</style></head><body>
<header>
  <h1>🏦 Meridian Credit Analyzer</h1>
  <span class="sub">3-agent Financial Statement Analyzer · running on the cluster</span>
  <span id="badge">connecting…</span>
</header>
<main>
  <div class="samples" id="samples">
    <button>What was Kaveri Textiles revenue in FY26?</button>
    <button>What is Sahyadri Foods current ratio for FY26?</button>
    <button>How has Kaveri revenue changed from FY24 to FY26?</button>
    <button>Prepare a red-flag summary on Kaveri Textiles for FY26.</button>
    <button>Is there anything in Kaveri auditor report we should worry about?</button>
  </div>
  <div id="chat"></div>
  <form id="f"><input id="q" placeholder="Ask about Kaveri Textiles or Sahyadri Foods…" autocomplete="off"><button class="send" id="s">Ask</button></form>
</main>
<script>
const chat=document.getElementById('chat'),q=document.getElementById('q'),s=document.getElementById('s'),f=document.getElementById('f');
function esc(t){const d=document.createElement('div');d.textContent=t;return d.innerHTML;}
// turn a markdown pipe-table into a light html table; everything else stays as text
function render(t){t=esc(t||'');var lines=t.split('\\n'),out=[],tbl=[];
 function flush(){if(!tbl.length)return;var html='<table>';
   for(var i=0;i<tbl.length;i++){var row=tbl[i].replace(/^\\|/,'').replace(/\\|$/,'');
     if(/^[\\s|:-]+$/.test(row))continue;
     var cells=row.split('|'),tag=(i===0)?'th':'td';html+='<tr>';
     for(var j=0;j<cells.length;j++){html+='<'+tag+'>'+cells[j].trim()+'</'+tag+'>';}
     html+='</tr>';}
   html+='</table>';out.push(html);tbl=[];}
 for(var k=0;k<lines.length;k++){var l=lines[k];
   if(l.indexOf('|')>-1&&l.trim().charAt(0)==='|'){tbl.push(l.trim());}else{flush();out.push(l);}}
 flush();return out.join('\\n');}
function add(who,html){const r=document.createElement('div');r.className='row '+who;r.innerHTML='<div class="bub">'+html+'</div>';chat.appendChild(r);r.scrollIntoView();return r.querySelector('.bub');}
async function health(){try{const h=await (await fetch('health')).json();
  document.getElementById('badge').innerHTML='env <b>'+h.env+'</b> · pod <b>'+h.pod.slice(-5)+'</b> · <b>'+h.version+'</b>';}catch(e){document.getElementById('badge').textContent='API not reachable';}}
function metaLine(d){let m='pod <b>'+(d.pod||'').slice(-5)+'</b>';if(d.agents&&d.agents.length)m+=' · agents '+d.agents.join(', ');
  if(d.tools&&d.tools.length)m+=' · tools '+d.tools.join(', ');if(d.ms)m+=' · '+d.ms+' ms';return '<div class="meta">'+m+'</div>';}
function approvalBlock(d){const div=document.createElement('div');div.className='appr';
  let fl=(d.flags&&d.flags.length)?'<div class="flags">⚠ guardrail: '+d.flags.map(esc).join('; ')+'</div>':'';
  div.innerHTML='<div class="t">👩‍💼 This report needs a senior analyst to approve before it is sent.</div>'+fl+
    '<button class="ok">✅ Approve</button><button class="no">❌ Reject</button>';
  div.querySelector('.ok').onclick=()=>decide(d.thread_id,true,div);
  div.querySelector('.no').onclick=()=>decide(d.thread_id,false,div);return div;}
async function decide(tid,yes,div){div.innerHTML='<div class="dots">sending decision…</div>';
  try{const d=await (await fetch('approve',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({thread_id:tid,approved:yes,by:'Reviewer (web)',note:''})})).json();
   const b=add('bot',(yes?'':'<b>Rejected.</b> ')+render(d.answer||d.draft||'(no answer)'));b.innerHTML+=metaLine(d);}
  catch(e){add('bot','Error sending decision: '+esc(e.message));}}
async function ask(text){add('me',esc(text));q.value='';s.disabled=true;
  const bot=add('bot','<span class="dots">the agent team is working…</span>');
  try{const res=await fetch('analyze',{method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({question:text,user:'web'})});
   if(!res.ok){bot.innerHTML='Server error ('+res.status+'). The analyzer crashed on this question.';s.disabled=false;return;}
   const d=await res.json();
   if(d.status==='needs_approval'){bot.innerHTML='<b>Draft red-flag report:</b><br>'+render(d.draft)+metaLine(d);
     bot.appendChild(approvalBlock(d));}
   else{bot.innerHTML=render(d.answer)+metaLine(d);}}
  catch(e){bot.innerHTML='Could not reach the API: '+esc(e.message);}
  s.disabled=false;q.focus();}
f.onsubmit=e=>{e.preventDefault();const t=q.value.trim();if(t)ask(t);};
document.querySelectorAll('#samples button').forEach(b=>b.onclick=()=>{q.value=b.textContent;ask(b.textContent);});
health();
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def home():
    return PAGE


@app.post("/analyze")
def analyze(body: AskIn):
    t0, tid = time.perf_counter(), uuid.uuid4().hex[:12]
    cfg, _ = lf_config(user=body.user, session=f"api-{ENV}", tags=["api", ENV, VERSION], name="analyze")
    final, pauses = run_graph(GRAPH, {"request": body.question, "audit": [], "evidence": [], "tools_used": []},
                              thread_id=tid, decide=None, show=False, config_extra=cfg)
    lf_flush()
    return _reply(final, pauses, tid, t0)


@app.post("/approve")
def approve(body: DecisionIn):
    t0 = time.perf_counter()
    state = GRAPH.get_state({"configurable": {"thread_id": body.thread_id}})
    if not state.next:
        raise HTTPException(404, f"No paused run {body.thread_id} on pod {POD} (sticky session lost? In prod: PostgresSaver).")
    final, pauses = run_graph(GRAPH, Command(resume={"approved": body.approved, "by": body.by, "note": body.note}),
                              thread_id=body.thread_id, decide=None, show=False)
    return _reply(final, pauses, body.thread_id, t0)
