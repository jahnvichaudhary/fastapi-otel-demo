from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
import time
import random
import logging
import json
from datetime import datetime
from collections import defaultdict, deque


request_count = defaultdict(int)
error_count = defaultdict(int)
latency_log = deque(maxlen=500)   
start_time = time.time()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] - %(message)s"
)
logger = logging.getLogger("otel-demo")

app = FastAPI(
    title="FastAPI Observability Demo",
    description="Demonstrates OpenTelemetry concepts — traces, metrics, logs — without heavy infra.",
    version="1.0.0",
)


@app.middleware("http")
async def observe(request: Request, call_next):
    t0 = time.time()
    path = request.url.path
    method = request.method

  
    trace_id = f"{random.randint(0, 0xFFFFFFFFFFFFFFFF):016x}"
    span_id  = f"{random.randint(0, 0xFFFFFFFF):08x}"

    try:
        response = await call_next(request)
        status = response.status_code
    except Exception as exc:
        status = 500
        error_count[path] += 1
        raise exc
    finally:
        elapsed_ms = (time.time() - t0) * 1000
        request_count[f"{method} {path}"] += 1
        latency_log.append({
            "trace_id": trace_id,
            "span_id": span_id,
            "path": path,
            "method": method,
            "status": status,
            "latency_ms": round(elapsed_ms, 2),
            "timestamp": datetime.utcnow().isoformat() + "Z",
        })
        logger.info(
            f"trace_id={trace_id} span_id={span_id} "
            f"{method} {path} -> {status} ({elapsed_ms:.1f}ms)"
        )

    return response


@app.get("/", response_class=HTMLResponse, tags=["UI"])
async def dashboard():
    """Live observability dashboard — no Grafana needed."""
    return HTMLResponse(content=open("/app/dashboard.html").read() if False else DASHBOARD_HTML)

@app.get("/health", tags=["Ops"])
async def health():
    return {"status": "ok", "uptime_seconds": round(time.time() - start_time, 1)}

@app.get("/io_task", tags=["Demo"])
async def io_task():
    """Simulates an I/O-bound task (DB query, network call)."""
    delay = random.uniform(0.05, 0.3)
    await _simulate_io(delay)
    return {"task": "io", "simulated_delay_ms": round(delay * 1000, 1)}

@app.get("/cpu_task", tags=["Demo"])
async def cpu_task():
    """Simulates a CPU-bound task."""
    result = sum(i * i for i in range(100_000))
    return {"task": "cpu", "result_checksum": result % 999983}

@app.get("/random_status", tags=["Demo"])
async def random_status():
    """Randomly returns 200, 400, or 500 — generates error metrics."""
    code = random.choices([200, 400, 500], weights=[70, 20, 10])[0]
    if code == 400:
        raise HTTPException(status_code=400, detail="Bad request (simulated)")
    if code == 500:
        raise HTTPException(status_code=500, detail="Internal error (simulated)")
    return {"status": "ok", "code": code}

@app.get("/chain", tags=["Demo"])
async def chain():
    """Simulates a multi-service chain call with propagated trace context."""
    trace_id = f"{random.randint(0, 0xFFFFFFFFFFFFFFFF):016x}"
    spans = []
    for svc in ["auth-service", "user-service", "payment-service"]:
        delay = random.uniform(0.01, 0.1)
        await _simulate_io(delay)
        spans.append({
            "service": svc,
            "trace_id": trace_id,
            "span_id": f"{random.randint(0, 0xFFFFFFFF):08x}",
            "duration_ms": round(delay * 1000, 1),
        })
        logger.info(f"trace_id={trace_id} chain hop -> {svc}")
    return {"trace_id": trace_id, "chain": spans}


@app.get("/metrics", tags=["Observability"])
async def metrics():
    """Prometheus-style metrics (text format)."""
    uptime = round(time.time() - start_time, 1)
    lines = [
        "# HELP app_uptime_seconds Total uptime",
        "# TYPE app_uptime_seconds gauge",
        f"app_uptime_seconds {uptime}",
        "",
        "# HELP http_requests_total Total HTTP requests per route",
        "# TYPE http_requests_total counter",
    ]
    for route, count in request_count.items():
        safe = route.replace(" ", "_").replace("/", "_").strip("_")
        lines.append(f'http_requests_total{{route="{route}"}} {count}')
    lines += [
        "",
        "# HELP http_errors_total Total HTTP errors per path",
        "# TYPE http_errors_total counter",
    ]
    for path, count in error_count.items():
        lines.append(f'http_errors_total{{path="{path}"}} {count}')
    return JSONResponse(
        content="\n".join(lines),
        media_type="text/plain; version=0.0.4"
    )

@app.get("/traces", tags=["Observability"])
async def traces(limit: int = 20):
    """Last N request traces (mimics Tempo trace list)."""
    recent = list(latency_log)[-limit:][::-1]
    return {"count": len(recent), "traces": recent}

@app.get("/logs", tags=["Observability"])
async def logs(limit: int = 20):
    """Last N structured logs (mimics Loki log stream)."""
    recent = list(latency_log)[-limit:][::-1]
    log_lines = [
        f"{t['timestamp']} INFO [app] trace_id={t['trace_id']} span_id={t['span_id']} "
        f"{t['method']} {t['path']} -> {t['status']} ({t['latency_ms']}ms)"
        for t in recent
    ]
    return {"count": len(log_lines), "logs": log_lines}


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>FastAPI Observability Demo</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Syne:wght@400;700;800&display=swap');
  :root {
    --bg: #0a0e17; --panel: #111827; --border: #1e2d40;
    --green: #00ff88; --blue: #38bdf8; --orange: #fb923c;
    --red: #f87171; --text: #e2e8f0; --muted: #64748b;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: 'Syne', sans-serif; min-height: 100vh; }
  header { padding: 24px 32px; border-bottom: 1px solid var(--border); display: flex; align-items: center; gap: 16px; }
  .logo { width: 36px; height: 36px; background: var(--green); border-radius: 8px; display: flex; align-items: center; justify-content: center; font-weight: 800; color: #000; font-size: 14px; }
  h1 { font-size: 18px; font-weight: 700; }
  .subtitle { color: var(--muted); font-size: 13px; font-family: 'JetBrains Mono', monospace; margin-top: 2px; }
  .status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--green); margin-left: auto; box-shadow: 0 0 8px var(--green); animation: pulse 2s infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.4} }
  main { padding: 24px 32px; max-width: 1200px; margin: 0 auto; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 24px; }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 20px; }
  .card-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.1em; color: var(--muted); font-family: 'JetBrains Mono', monospace; }
  .card-value { font-size: 32px; font-weight: 800; margin: 8px 0 4px; }
  .card-sub { font-size: 12px; color: var(--muted); font-family: 'JetBrains Mono', monospace; }
  .green { color: var(--green); } .blue { color: var(--blue); } .orange { color: var(--orange); } .red { color: var(--red); }
  .section-title { font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); margin-bottom: 12px; font-family: 'JetBrains Mono', monospace; }
  .trace-table { width: 100%; border-collapse: collapse; font-family: 'JetBrains Mono', monospace; font-size: 12px; }
  .trace-table th { text-align: left; padding: 8px 12px; color: var(--muted); border-bottom: 1px solid var(--border); font-weight: 400; font-size: 11px; }
  .trace-table td { padding: 8px 12px; border-bottom: 1px solid #0d1520; }
  .trace-table tr:hover td { background: #0d1520; }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; }
  .badge-200 { background: #052e16; color: var(--green); }
  .badge-400 { background: #431407; color: var(--orange); }
  .badge-500 { background: #3f1212; color: var(--red); }
  .endpoints { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; margin-bottom: 24px; }
  .ep-btn { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 12px 16px; cursor: pointer; display: flex; align-items: center; gap: 10px; transition: border-color .2s, transform .1s; text-align: left; color: var(--text); }
  .ep-btn:hover { border-color: var(--blue); transform: translateY(-1px); }
  .ep-method { font-size: 10px; font-weight: 700; font-family: 'JetBrains Mono', monospace; color: var(--green); background: #052e16; padding: 2px 6px; border-radius: 3px; }
  .ep-path { font-family: 'JetBrains Mono', monospace; font-size: 13px; }
  .ep-desc { font-size: 11px; color: var(--muted); margin-top: 2px; }
  #result-box { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 16px; margin-top: 12px; font-family: 'JetBrains Mono', monospace; font-size: 12px; white-space: pre-wrap; min-height: 80px; color: var(--blue); display: none; }
  .bar-chart { display: flex; flex-direction: column; gap: 8px; }
  .bar-row { display: flex; align-items: center; gap: 10px; font-size: 11px; font-family: 'JetBrains Mono', monospace; }
  .bar-label { width: 160px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex-shrink: 0; }
  .bar-track { flex: 1; height: 6px; background: #1e2d40; border-radius: 3px; overflow: hidden; }
  .bar-fill { height: 100%; background: var(--green); border-radius: 3px; transition: width 0.5s ease; }
  .bar-count { width: 40px; text-align: right; color: var(--text); }
  .two-col { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 24px; }
  @media(max-width:700px){ .two-col{grid-template-columns:1fr;} header{padding:16px;} main{padding:16px;} }
  .refresh-btn { margin-left: auto; background: transparent; border: 1px solid var(--border); color: var(--muted); padding: 6px 14px; border-radius: 6px; cursor: pointer; font-size: 12px; font-family: 'JetBrains Mono', monospace; transition: border-color .2s; }
  .refresh-btn:hover { border-color: var(--green); color: var(--green); }
  .latency-badge { font-size: 11px; }
  .lat-fast { color: var(--green); } .lat-mid { color: var(--orange); } .lat-slow { color: var(--red); }
</style>
</head>
<body>
<header>
  <div class="logo">OT</div>
  <div>
    <h1>FastAPI Observability Demo</h1>
    <div class="subtitle">traces · metrics · logs — OpenTelemetry concepts</div>
  </div>
  <div class="status-dot" title="Live"></div>
</header>
<main>
  <div class="grid" id="stat-cards">
    <div class="card"><div class="card-label">Total Requests</div><div class="card-value green" id="stat-total">—</div><div class="card-sub">since startup</div></div>
    <div class="card"><div class="card-label">Uptime</div><div class="card-value blue" id="stat-uptime">—</div><div class="card-sub">seconds</div></div>
    <div class="card"><div class="card-label">Avg Latency</div><div class="card-value orange" id="stat-latency">—</div><div class="card-sub">ms (last 50)</div></div>
    <div class="card"><div class="card-label">Error Rate</div><div class="card-value red" id="stat-errors">—</div><div class="card-sub">4xx + 5xx</div></div>
  </div>

  <div class="two-col">
    <div class="card">
      <div class="section-title" style="margin-bottom:16px">Request Volume by Route</div>
      <div class="bar-chart" id="bar-chart"></div>
    </div>
    <div class="card">
      <div class="section-title" style="margin-bottom:16px">Try an Endpoint</div>
      <div class="endpoints" id="ep-list"></div>
      <pre id="result-box"></pre>
    </div>
  </div>

  <div class="card">
    <div style="display:flex;align-items:center;margin-bottom:12px">
      <div class="section-title" style="margin:0">Live Traces</div>
      <button class="refresh-btn" onclick="loadTraces()">↻ refresh</button>
    </div>
    <table class="trace-table">
      <thead><tr><th>Trace ID</th><th>Path</th><th>Method</th><th>Status</th><th>Latency</th><th>Timestamp</th></tr></thead>
      <tbody id="trace-body"></tbody>
    </table>
  </div>
</main>

<script>
const ENDPOINTS = [
  { path: '/io_task',      desc: 'Simulated I/O delay' },
  { path: '/cpu_task',     desc: 'CPU computation' },
  { path: '/random_status',desc: 'Random 200/400/500' },
  { path: '/chain',        desc: 'Multi-service trace chain' },
  { path: '/health',       desc: 'Health check' },
];

function latClass(ms){ return ms<100?'lat-fast':ms<300?'lat-mid':'lat-slow'; }

async function loadStats(){
  try{
    const [h, t] = await Promise.all([fetch('/health').then(r=>r.json()), fetch('/traces?limit=50').then(r=>r.json())]);
    document.getElementById('stat-uptime').textContent = h.uptime_seconds;
    const traces = t.traces||[];
    document.getElementById('stat-total').textContent = traces.length;
    if(traces.length){
      const avg = traces.reduce((a,x)=>a+x.latency_ms,0)/traces.length;
      document.getElementById('stat-latency').textContent = avg.toFixed(1);
      const errs = traces.filter(x=>x.status>=400).length;
      document.getElementById('stat-errors').textContent = ((errs/traces.length)*100).toFixed(1)+'%';
    }
  }catch(e){}
}

async function loadMetrics(){
  try{
    const text = await fetch('/metrics').then(r=>r.text());
    const lines = text.split('\n').filter(l=>l.startsWith('http_requests_total{'));
    const data = lines.map(l=>{
      const m = l.match(/route="([^"]+)"}\s+(\d+)/);
      return m?{route:m[1],count:parseInt(m[2])}:null;
    }).filter(Boolean).sort((a,b)=>b.count-a.count).slice(0,8);
    const max = data[0]?.count||1;
    document.getElementById('bar-chart').innerHTML = data.map(d=>`
      <div class="bar-row">
        <div class="bar-label" title="${d.route}">${d.route}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${(d.count/max)*100}%"></div></div>
        <div class="bar-count">${d.count}</div>
      </div>`).join('');
  }catch(e){}
}

async function loadTraces(){
  try{
    const t = await fetch('/traces?limit=15').then(r=>r.json());
    document.getElementById('trace-body').innerHTML = (t.traces||[]).map(tr=>`
      <tr>
        <td style="color:var(--muted);font-size:11px">${tr.trace_id.slice(0,12)}…</td>
        <td>${tr.path}</td>
        <td>${tr.method}</td>
        <td><span class="badge badge-${tr.status}">${tr.status}</span></td>
        <td class="latency-badge ${latClass(tr.latency_ms)}">${tr.latency_ms}ms</td>
        <td style="color:var(--muted);font-size:11px">${tr.timestamp.slice(11,19)}</td>
      </tr>`).join('');
  }catch(e){}
}

function buildEndpoints(){
  document.getElementById('ep-list').innerHTML = ENDPOINTS.map(e=>`
    <button class="ep-btn" onclick="callEndpoint('${e.path}')">
      <span class="ep-method">GET</span>
      <div><div class="ep-path">${e.path}</div><div class="ep-desc">${e.desc}</div></div>
    </button>`).join('');
}

async function callEndpoint(path){
  const box = document.getElementById('result-box');
  box.style.display='block'; box.textContent='loading…';
  try{
    const r = await fetch(path);
    const data = await r.json();
    box.textContent = JSON.stringify(data,null,2);
    loadStats(); loadMetrics(); loadTraces();
  }catch(e){ box.textContent='Error: '+e.message; }
}

function init(){ buildEndpoints(); loadStats(); loadMetrics(); loadTraces(); }
init();
setInterval(()=>{ loadStats(); loadMetrics(); loadTraces(); }, 5000);
</script>
</body>
</html>"""
