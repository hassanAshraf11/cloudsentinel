import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Chart, registerables } from "chart.js";
import {
  Activity, BarChart3, Bell, Columns3, Download, LayoutDashboard, LogOut, Menu,
  RefreshCw, ScrollText, Search, Server, ShieldCheck, Users, X, Check,
} from "lucide-react";
import { api, type Me } from "./api";

Chart.register(...registerables);
const HUES: Record<string, string> = { critical: "#ff6b8a", high: "#ffab6b", medium: "#ffc46b", low: "#6bb8ff" };
const PAGES: [string, string][] = [
  ["overview", "Overview"], ["events", "Events"], ["alerts", "Alerts"], ["triage", "Triage"],
  ["hunt", "Threat hunt"], ["analytics", "Analytics"], ["rules", "Detection rules"],
  ["status", "System status"], ["users", "Users"], ["audit", "Audit log"],
  ["profile", "Your profile"],
];
const title = (id: string) => PAGES.find(([k]) => k === id)?.[1] ?? "Overview";

type Toast = { id: number; text: string; error?: boolean };

/* ---------- primitives ---------- */
function Badge({ value }: { value?: string | null }) {
  return <span className={`badge b-${value || "info"}`}>{value || "unknown"}</span>;
}
function KPI({ label, value, icon, onClick }: { label: string; value: any; icon: React.ReactNode; onClick?: () => void }) {
  return (
    <div className="card" onClick={onClick}>
      <div className="lbl"><span>{label}</span><span className="ico">{icon}</span></div>
      <div className="val">{typeof value === "number" ? value.toLocaleString() : (value ?? "—")}</div>
    </div>
  );
}
function ChartCanvas({ kind, series, labels, height = 240 }: { kind: "line" | "doughnut"; series: any; labels?: string[]; height?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const chart = useRef<Chart | null>(null);
  useEffect(() => {
    if (!ref.current) return;
    chart.current?.destroy();
    const grid = "rgba(34,51,78,.8)";
    if (kind === "line") {
      const datasets = (Array.isArray(series) ? series : []).map((s: any, i: number) => ({
        label: s.label, data: s.data, borderColor: s.color || ["#4ee1c1", "#ffc46b", "#8f9bff", "#6bb8ff"][i % 4],
        backgroundColor: s.fill ? "rgba(78,225,193,.13)" : "transparent", fill: !!s.fill, borderWidth: 2, tension: 0.25, pointRadius: 0,
      }));
      chart.current = new Chart(ref.current, {
        type: "line", data: { labels, datasets },
        options: { responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
          plugins: { legend: { display: datasets.length > 1, position: "bottom", labels: { color: "#8ba2bf", usePointStyle: true, boxWidth: 8, padding: 12 } } },
          scales: { x: { ticks: { color: "#8ba2bf", maxTicksLimit: 7 }, grid: { display: false } },
            y: { beginAtZero: true, ticks: { color: "#8ba2bf", precision: 0 }, grid: { color: grid } } } },
      });
    } else {
      const keys = Object.keys(HUES);
      const values = keys.map((k) => series[k] || 0);
      chart.current = new Chart(ref.current, {
        type: "doughnut", data: { labels: keys, datasets: [{ data: values, backgroundColor: Object.values(HUES), borderWidth: 0, spacing: 2 }] },
        options: { cutout: "78%", responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } } },
      });
    }
    return () => chart.current?.destroy();
  }, [kind, JSON.stringify(series), JSON.stringify(labels)]);
  return <div className="chart" style={{ height }}><canvas ref={ref} /></div>;
}
function Ranks({ data, empty }: { data: Record<string, number>; empty: string }) {
  const entries = Object.entries(data || {});
  if (!entries.length) return <p className="empty">{empty}</p>;
  const max = Math.max(...entries.map(([, v]) => v));
  return (
    <div className="ranks">
      {entries.map(([label, count]) => (
        <div className="rank" key={label}><span>{label}</span>
          <div className="track"><i style={{ width: `${(100 * count) / max}%` }} /></div><b>{count}</b></div>
      ))}
    </div>
  );
}

/* ---------- shell ---------- */
export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);
  const [page, setPage] = useState("overview");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [openAlerts, setOpenAlerts] = useState(0);
  const now = new Date();
  useEffect(() => {
    const load = () => api.overview("24").then((d) => setOpenAlerts(d?.states?.open || 0)).catch(() => {});
    load(); const t = setInterval(load, 60000); return () => clearInterval(t);
  }, []);

  const notify = useCallback((text: string, error = false) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text, error }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4200);
  }, []);

  useEffect(() => {
    api.me().then((m) => { setMe(m); const h = location.hash.replace("#/", ""); if (h) setPage(h); })
      .catch(() => setMe(null)).finally(() => setReady(true));
  }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPaletteOpen((p) => !p); }
      if (e.key === "Escape") setPaletteOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const go = (id: string) => { setPage(id); location.hash = `#/${id}`; setNavOpen(false); };

  if (!ready) return <div className="login"><div className="box"><p>Loading workspace…</p></div></div>;
  if (!me) return <Login onDone={setMe} />;

  return (
    <div className="app">
      <aside id="rail" className={`rail ${navOpen ? "open" : ""}`}>
        <div className="brand"><span className="logo">CS</span>CloudSentinel</div>
        <div className="cap">Operations</div>
        <nav className="nav">
          {[["overview", LayoutDashboard], ["events", Activity], ["alerts", Bell], ["triage", Columns3], ["hunt", Search], ["analytics", BarChart3]].map(([id, I]: any) => (
            <button key={id} className={page === id ? "on" : ""} onClick={() => go(id)}><I size={18} />{title(id)}
              {id === "alerts" && openAlerts > 0 && <span style={{ marginLeft: "auto", background: "var(--danger)", color: "#04070d", borderRadius: 999, padding: "1px 8px", fontSize: 11, fontWeight: 800 }}>{openAlerts}</span>}
            </button>
          ))}
        </nav>
        <div className="cap">Configure</div>
        <nav className="nav">
          {[["rules", ShieldCheck], ["status", Server]].map(([id, I]: any) => (
            <button key={id} className={page === id ? "on" : ""} onClick={() => go(id)}><I size={18} />{title(id)}</button>
          ))}
          <button className={page === "profile" ? "on" : ""} onClick={() => go("profile")}><Users size={18} />Your profile</button>
          {me.admin && (<>
            <button className={page === "users" ? "on" : ""} onClick={() => go("users")}><Users size={18} />Users</button>
            <button className={page === "audit" ? "on" : ""} onClick={() => go("audit")}><ScrollText size={18} />Audit log</button>
          </>)}
        </nav>
        <div className="rail-foot">
          <div className="who"><span className="avatar">{me.username[0].toUpperCase()}</span>{me.username} · {me.role}</div>
          <small>Local workspace · v0.8.0</small>
          <button className="ghost" onClick={async () => { await api.logout(); setMe(null); }}><LogOut size={15} /> Sign out</button>
        </div>
      </aside>

      <div className="main">
        <header className="top">
          <button id="menu" className="ghost menu" aria-label="Toggle navigation" aria-expanded={navOpen} onClick={() => setNavOpen((o) => !o)}><Menu size={16} /></button>
          <span className="crumb">Workspace / {title(page)}</span>
          <span className="top-spacer" />
          <span className="pill"><i />Live</span>
          <button className="ghost search-chip" onClick={() => setPaletteOpen(true)} aria-label="Open command palette"><Search size={15} /> Search <small>Ctrl K</small></button>
          <button className="ghost profile-chip" onClick={() => go("profile")} title="Your profile">
            <span className="avatar" style={{ width: 26, height: 26, borderRadius: 9, fontSize: 12 }}>{me.username[0].toUpperCase()}</span>{me.username}
          </button>
          <span className="clock">{now.toISOString().slice(11, 19)} UTC</span>
        </header>
        <div className="wrap">{renderPage(page, { me, go, notify })}</div>
      </div>

      {paletteOpen && <Palette onClose={() => setPaletteOpen(false)} onGo={go} />}
      <div className="toast-wrap">{toasts.map((t) => <div key={t.id} className={`toast ${t.error ? "err" : ""}`}>{t.text}</div>)}</div>
    </div>
  );
}

function Palette({ onClose, onGo }: { onClose: () => void; onGo: (id: string) => void }) {
  const [q, setQ] = useState("");
  const items = PAGES.filter(([id, label]) => (id + label).toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="palette" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="pbox">
        <input autoFocus placeholder="Search pages and actions…" value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && items[0]) { onGo(items[0][0]); onClose(); } }} />
        <div className="plist">
          {items.map(([id, label]) => <button key={id} onClick={() => { onGo(id); onClose(); }}><Search size={16} />{label}<small>Go</small></button>)}
          {!items.length && <p className="empty">No matches.</p>}
        </div>
      </div>
    </div>
  );
}

function Login({ onDone }: { onDone: (m: Me) => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError("");
    try { await api.login(username, password); onDone(await api.me()); }
    catch (err: any) { setError(err.message); }
  };
  return (
    <div className="login"><div className="box">
      <div className="brand"><span className="logo">CS</span>CloudSentinel</div>
      <h1>Workspace access</h1><p>Sign in to the security operations console.</p>
      <form onSubmit={submit}>
        <label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoFocus autoComplete="current-password" /></label>
        {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
        <button className="primary" type="submit">Open console</button>
      </form>
    </div></div>
  );
}

/* ---------- pages ---------- */
function renderPage(page: string, ctx: { me: Me; go: (id: string) => void; notify: (t: string, e?: boolean) => void }) {
  switch (page) {
    case "events": return <Events ctx={ctx} />;
    case "alerts": return <Alerts ctx={ctx} />;
    case "triage": return <Triage ctx={ctx} />;
    case "hunt": return <Hunt ctx={ctx} />;
    case "analytics": return <Analytics />;
    case "rules": return <Rules ctx={ctx} />;
    case "status": return <Status />;
    case "users": return <UsersPage ctx={ctx} />;
    case "audit": return <AuditPage />;
    case "profile": return <Profile ctx={ctx} />;
    default: return <Overview ctx={ctx} />;
  }
}

function Hours({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="1">Last hour</option><option value="6">Last 6 hours</option>
      <option value="24">Last 24 hours</option><option value="168">Last 7 days</option>
    </select>
  );
}

function Overview({ ctx }: any) {
  const [hours, setHours] = useState("24");
  const [d, setD] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true);
    try { setD(await api.overview(hours)); } catch (e: any) { ctx.notify(e.message, true); } finally { setBusy(false); }
  }, [hours]);
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]);
  const labels = useMemo(() => (d?.event_series || []).map((_: any, i: number) => {
    const t = new Date(Date.parse(d.start) + ((Date.parse(d.end) - Date.parse(d.start)) * i) / 24);
    return t.toISOString().slice(11, 16);
  }), [d]);
  return (
    <>
      <div className="head"><div><h1>Security overview</h1><p>Live posture across detections, hosts and analyst workflow.</p></div>
        <div className="row"><Hours value={hours} onChange={setHours} /><button className="ghost" onClick={load}><RefreshCw size={15} /> Refresh</button></div></div>
      <div className="metrics">
        <KPI label="Security events" value={d?.events} icon={<Activity size={18} />} onClick={() => ctx.go("events")} />
        <KPI label="Total alerts" value={d?.alerts} icon={<Bell size={18} />} onClick={() => ctx.go("alerts")} />
        <KPI label="High severity" value={d?.severity?.high || 0} icon={<ShieldCheck size={18} />} onClick={() => ctx.go("triage")} />
        <KPI label="Active rules" value={d?.active_rules} icon={<ShieldCheck size={18} />} onClick={() => ctx.go("rules")} />
      </div>
      <div className="grid2">
        <section className="panel"><div className="pt"><h2>Activity timeline</h2><span>Events vs alerts</span></div>
          {d && <ChartCanvas kind="line" labels={labels} series={[{ label: "Events", data: d.event_series, fill: true }, { label: "Alerts", data: d.alert_series, color: "#ffc46b" }]} />}</section>
        <section className="panel"><div className="pt"><h2>Alert severity</h2></div>
          <div className="ring">{d && <ChartCanvas2 d={d} />}</div>
          <div style={{ padding: "0 20px 16px" }}>{d && Object.keys(HUES).map((k) => <div className="rank" key={k}><span style={{ textTransform: "capitalize" }}>{k}</span><div className="track"><i style={{ width: `${d.alerts ? (100 * (d.severity[k] || 0)) / d.alerts : 0}%`, background: HUES[k] }} /></div><b>{d.severity[k] || 0}</b></div>)}</div>
        </section>
      </div>
      <section className="panel"><div className="pt"><h2>Recent detections</h2><a onClick={() => ctx.go("triage")} style={{ cursor: "pointer" }}>Open triage →</a></div>
        <div className="table-responsive"><table><thead><tr><th>Alert</th><th>Severity</th><th>Host</th><th>Status</th><th>Created</th></tr></thead>
          <tbody>{(d?.recent || []).map((a: any) => <tr key={a.id} className="click" onClick={() => ctx.go("alerts")}><td><b>{a.title}</b><small>{a.rule} · #{a.id}</small></td><td><Badge value={a.severity} /></td><td>{a.host || "—"}</td><td><Badge value={a.status} /></td><td>{a.created_at?.slice(5, 16).replace("T", " ")}</td></tr>)}</tbody></table></div>
        {d && !d.recent.length && <p className="empty">No alerts in range.</p>}</section>
      <div className="grid-half">
        <section className="panel"><div className="pt"><h2>Alerts by rule</h2></div><Ranks data={d?.rules || {}} empty="No rule matches." /></section>
        <section className="panel"><div className="pt"><h2>Most active hosts</h2></div><Ranks data={d?.hosts || {}} empty="No hosts." /></section>
      </div>
      <div className="grid-half">
        <section className="panel"><div className="pt"><h2>Most active accounts</h2></div><Ranks data={d?.usernames || {}} empty="No accounts." /></section>
        <section className="panel"><div className="pt"><h2>Top source addresses</h2></div><Ranks data={d?.sources || {}} empty="No sources." /></section>
      </div>
    </>
  );
}
function ChartCanvas2({ d }: { d: any }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const chart = useRef<Chart | null>(null);
  useEffect(() => {
    if (!ref.current) return;
    chart.current?.destroy();
    const keys = Object.keys(HUES);
    chart.current = new Chart(ref.current, { type: "doughnut",
      data: { labels: keys, datasets: [{ data: keys.map((k) => d.severity[k] || 0), backgroundColor: Object.values(HUES), borderWidth: 0, spacing: 2 }] },
      options: { cutout: "80%", animation: false, plugins: { legend: { display: false } }, maintainAspectRatio: true } });
    return () => chart.current?.destroy();
  }, [JSON.stringify(d.severity)]);
  return <canvas ref={ref} />;
}

function Events({ ctx }: any) {
  const [params, setParams] = useState<Record<string, any>>({ limit: 25, offset: 0 });
  const [data, setData] = useState<any>({ items: [], total: 0 });
  const [q, setQ] = useState("");
  const [detail, setDetail] = useState<any>(null);
  const load = useCallback(async (p = params) => { try { setData(await api.events(p)); } catch (e: any) { ctx.notify(e.message, true); } }, [params]);
  useEffect(() => { load(params); }, [params]);
  const set = (patch: Record<string, any>) => setParams((p) => ({ ...p, ...patch, offset: patch.offset ?? 0 }));
  return (
    <>
      <div className="head"><div><h1>Event explorer</h1><p>Search and pivot across normalized security events.</p></div>
        <div className="row"><a className="ghost" href={`/api/v2/events?${new URLSearchParams({ ...params, limit: "100" } as any)}`}><Download size={15} /> Export</a><button className="ghost" onClick={() => load()}><RefreshCw size={15} /> Refresh</button></div></div>
      <section className="panel"><div className="row" style={{ padding: 18, gap: 12 }}>
        <div className="search"><Search size={16} /><input placeholder="Search message, user, host…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && set({ q })} /></div>
        <select value={params.event_type || ""} onChange={(e) => set({ event_type: e.target.value })}><option value="">All types</option>{["authentication_failure", "authentication_success", "user_created", "privilege_granted", "service_stopped", "configuration_changed", "application_error"].map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select>
        <select value={params.severity || ""} onChange={(e) => set({ severity: e.target.value })}><option value="">All severities</option>{["info", "low", "medium", "high", "critical"].map((s) => <option key={s}>{s}</option>)}</select>
        <button className="primary" onClick={() => set({ q })}>Apply</button></div></section>
      <section className="panel"><div className="pt"><h2>Events</h2><span>{data.total.toLocaleString()} matching</span></div>
        <div className="table-responsive"><table><thead><tr><th>ID</th><th>Occurred</th><th>Type</th><th>Severity</th><th>Account / IP</th><th>Host</th><th>Message</th></tr></thead>
          <tbody>{data.items.map((e: any) => <tr key={e.id} className="click" onClick={() => setDetail(e)}>
            <td>#{e.id}</td><td>{e.occurred_at.slice(5, 16).replace("T", " ")}</td><td>{e.event_type.replace(/_/g, " ")}</td><td><Badge value={e.severity} /></td>
            <td>{e.username || "—"}<small>{e.source_ip || "—"}</small></td><td>{e.host || "—"}</td><td>{e.message}</td></tr>)}</tbody></table></div>
        <Pager data={data} params={params} setParams={setParams} />
      </section>
      {detail && <Drawer onClose={() => setDetail(null)} title={`Event #${detail.id}`}>
        <div className="dl">{Object.entries({ Occurred: detail.occurred_at, Received: detail.received_at, Type: detail.event_type, Severity: detail.severity, Account: detail.username, "Source IP": detail.source_ip, Host: detail.host, Source: detail.source }).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v ?? "—")}</dd></div>)}</div>
        <pre style={{ background: "#0a1420", padding: 16, borderRadius: 12 }}>{detail.message}</pre></Drawer>}
    </>
  );
}

function Alerts({ ctx }: any) {
  const [params, setParams] = useState<Record<string, any>>({ limit: 25, offset: 0 });
  const [data, setData] = useState<any>({ items: [], total: 0 });
  const [detail, setDetail] = useState<any>(null);
  const load = useCallback(async (p = params) => { try { setData(await api.alerts(p)); } catch (e: any) { ctx.notify(e.message, true); } }, [params]);
  useEffect(() => { load(params); }, [params]);
  const set = (patch: Record<string, any>) => setParams((p) => ({ ...p, ...patch, offset: patch.offset ?? 0 }));
  return (
    <>
      <div className="head"><div><h1>Alert queue</h1><p>Triage detections and inspect evidence.</p></div>
        <div className="row"><a className="ghost" href={`/api/v2/alerts?${new URLSearchParams({ ...params, limit: "100" } as any)}`}><Download size={15} /> Export</a></div></div>
      <section className="panel"><div className="row" style={{ padding: 18 }}>
        <select value={params.status || ""} onChange={(e) => set({ status: e.target.value })}><option value="">All statuses</option>{["open", "acknowledged", "resolved"].map((s) => <option key={s}>{s}</option>)}</select>
        <select value={params.severity || ""} onChange={(e) => set({ severity: e.target.value })}><option value="">All severities</option>{["low", "medium", "high", "critical"].map((s) => <option key={s}>{s}</option>)}</select>
        <select value={params.rule || ""} onChange={(e) => set({ rule: e.target.value })}><option value="">All rules</option>{Array.from({ length: 11 }, (_, i) => `CS-${String(i + 1).padStart(3, "0")}`).map((c) => <option key={c}>{c}</option>)}</select></div></section>
      <section className="panel"><div className="pt"><h2>Alerts</h2><span>{data.total.toLocaleString()} matching</span></div>
        <div className="table-responsive"><table><thead><tr><th>Alert</th><th>Severity</th><th>Status</th><th>Host</th><th>Account / IP</th><th>Created</th></tr></thead>
          <tbody>{data.items.map((a: any) => <tr key={a.id} className="click" onClick={() => setDetail(a)}>
            <td><b>{a.title}</b><small>{a.rule} · #{a.id}</small></td><td><Badge value={a.severity} /></td><td><Badge value={a.status} /></td>
            <td>{a.host || "—"}</td><td>{a.username || "—"}<small>{a.source_ip || "—"}</small></td><td>{a.created_at.slice(5, 16).replace("T", " ")}</td></tr>)}</tbody></table></div>
        <Pager data={data} params={params} setParams={setParams} /></section>
      {detail && <AlertDrawer alert={detail} ctx={ctx} onClose={() => setDetail(null)} onChanged={() => { setDetail(null); load(); }} />}
    </>
  );
}

function AlertDrawer({ alert, ctx, onClose, onChanged }: any) {
  const [assignee, setAssignee] = useState(alert.assignee_id || "");
  const act = async (body: any, msg: string) => {
    try { await api.updateAlert(alert.id, body); ctx.notify(msg); onChanged(); } catch (e: any) { ctx.notify(e.message, true); }
  };
  return (
    <Drawer onClose={onClose} title={alert.title}>
      <div className="row"><Badge value={alert.severity} /><Badge value={alert.status} /><span className="muted">{alert.rule} · #{alert.id}</span></div>
      <div className="dl">{Object.entries({ Host: alert.host, Source: alert.source, Account: alert.username, "Source IP": alert.source_ip, Created: alert.created_at, Evidence: alert.evidence_count }).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v ?? "—")}</dd></div>)}</div>
      <p className="muted">{alert.description}</p>
      <div className="row" style={{ marginTop: 16 }}>
        {alert.status === "open" && <button className="primary" onClick={() => act({ status: "acknowledged" }, "Alert acknowledged.")}><Check size={15} /> Acknowledge</button>}
        {alert.status === "acknowledged" && <button className="primary" onClick={() => act({ status: "resolved" }, "Alert resolved.")}><Check size={15} /> Resolve</button>}
      </div>
      <div className="row" style={{ marginTop: 14 }}><input placeholder="Assignee user ID" value={assignee} onChange={(e) => setAssignee(e.target.value)} /><button className="ghost" onClick={() => act({ assignee_id: assignee ? Number(assignee) : null }, "Assignment saved.")}>Assign</button></div>
    </Drawer>
  );
}

function Triage({ ctx }: any) {
  const [lanes, setLanes] = useState<Record<string, any[]>>({ open: [], acknowledged: [], resolved: [] });
  const load = useCallback(async () => {
    const [o, a, r] = await Promise.all([
      api.alerts({ status: "open", limit: 40 }), api.alerts({ status: "acknowledged", limit: 40 }), api.alerts({ status: "resolved", limit: 40 }),
    ]);
    setLanes({ open: o.items, acknowledged: a.items, resolved: r.items });
  }, []);
  useEffect(() => { load(); }, [load]);
  const act = async (id: number, status: string) => { try { await api.updateAlert(id, { status }); ctx.notify(`Moved to ${status}.`); load(); } catch (e: any) { ctx.notify(e.message, true); } };
  return (
    <>
      <div className="head"><div><h1>Alert triage</h1><p>Move detections through the response workflow.</p></div><button className="ghost" onClick={load}><RefreshCw size={15} /> Refresh</button></div>
      <div className="board">
        {(["open", "acknowledged", "resolved"] as const).map((lane) => (
          <section className="lane" key={lane}><h3>{lane} <span>{lanes[lane].length}</span></h3>
            {lanes[lane].map((a) => (
              <article className="ticket" key={a.id}><div className="th"><b>#{a.id} {a.title}</b><Badge value={a.severity} /></div>
                <small>{a.rule} · {a.host || "—"} · {a.username || "—"}</small><small>{a.created_at.slice(5, 16).replace("T", " ")}</small>
                {lane !== "resolved" && <div className="row" style={{ marginTop: 10 }}><button className="ghost" onClick={() => act(a.id, lane === "open" ? "acknowledged" : "resolved")}>{lane === "open" ? "Acknowledge" : "Resolve"}</button></div>}
              </article>))}
            {!lanes[lane].length && <p className="empty">No {lane} detections.</p>}
          </section>))}
      </div>
    </>
  );
}

function Hunt({ ctx }: any) {
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [sev, setSev] = useState("");
  const [data, setData] = useState<any>({ items: [], total: 0 });
  const run = useCallback(async () => { try { setData(await api.events({ q, event_type: type, severity: sev, limit: 25 })); } catch (e: any) { ctx.notify(e.message, true); } }, [q, type, sev]);
  useEffect(() => { run(); }, []);
  return (
    <>
      <div className="head"><div><h1>Threat hunt</h1><p>Query normalized events and pivot on indicators.</p></div></div>
      <section className="panel"><div className="row" style={{ padding: 18 }}>
        <div className="search"><Search size={16} /><input placeholder="Search events, users, IPs…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && run()} /></div>
        <select value={type} onChange={(e) => setType(e.target.value)}><option value="">All types</option>{["authentication_failure", "authentication_success", "user_created", "privilege_granted", "service_stopped"].map((t) => <option key={t} value={t}>{t.replace(/_/g, " ")}</option>)}</select>
        <select value={sev} onChange={(e) => setSev(e.target.value)}><option value="">All severities</option>{["info", "low", "medium", "high", "critical"].map((s) => <option key={s}>{s}</option>)}</select>
        <button className="primary" onClick={run}>Run query</button></div>
        <div className="chips"><span className="chip">Quick pivots</span>
          {[["Failed logins", { event_type: "authentication_failure", severity: "high" }], ["Privilege grants", { event_type: "privilege_granted" }], ["Service stops", { event_type: "service_stopped" }], ["Open alerts", null]].map(([label, preset]: any) => (
            <button className="chip" key={label} onClick={() => { if (preset) { setType(preset.event_type || ""); setSev(preset.severity || ""); setQ(""); } else ctx.go("alerts"); }}>{label}</button>))}
        </div></section>
      <section className="panel"><div className="pt"><h2>Latest normalized events</h2><span>{data.total.toLocaleString()} matching</span></div>
        <div className="table-responsive"><table><thead><tr><th>ID</th><th>Occurred</th><th>Type</th><th>Severity</th><th>Account / IP</th><th>Host</th><th>Message</th></tr></thead>
          <tbody>{data.items.map((e: any) => <tr key={e.id}><td>#{e.id}</td><td>{e.occurred_at.slice(5, 16).replace("T", " ")}</td><td>{e.event_type.replace(/_/g, " ")}</td><td><Badge value={e.severity} /></td><td>{e.username || "—"}<small>{e.source_ip || "—"}</small></td><td>{e.host || "—"}</td><td>{e.message}</td></tr>)}</tbody></table></div></section>
    </>
  );
}

function Analytics() {
  const [hours, setHours] = useState("24");
  const [d, setD] = useState<any>(null);
  const load = useCallback(async () => { try { setD(await api.analytics(hours)); } catch {} }, [hours]);
  useEffect(() => { load(); }, [load]);
  const labels = useMemo(() => (d?.event_series || []).map((_: any, i: number) => new Date(Date.parse(d.start) + ((Date.parse(d.end) - Date.parse(d.start)) * i) / 24).toISOString().slice(11, 16)), [d]);
  const ruleSeries = d ? Object.entries(d.rule_series || {}).map(([code, data]: any) => ({ label: code, data })) : [];
  return (
    <>
      <div className="head"><div><h1>Detection analytics</h1><p>Trends, rule activity and top talkers.</p></div><Hours value={hours} onChange={setHours} /></div>
      <div className="metrics">
        <KPI label="Events analysed" value={d?.events} icon={<Activity size={18} />} />
        <KPI label="Alerts raised" value={d?.alerts} icon={<Bell size={18} />} />
        <KPI label="Active detections" value={d?.active_rules} icon={<ShieldCheck size={18} />} />
      </div>
      <div className="grid2">
        <section className="panel"><div className="pt"><h2>Event and alert trend</h2></div>{d && <ChartCanvas kind="line" labels={labels} series={[{ label: "Events", data: d.event_series, fill: true }, { label: "Alerts", data: d.alert_series, color: "#ffc46b" }]} />}</section>
        <section className="panel"><div className="pt"><h2>Alert severity</h2></div>{d && <ChartCanvas kind="doughnut" series={d.severity} height={200} />}</section>
      </div>
      <section className="panel"><div className="pt"><h2>Detection activity by rule</h2></div>{d && <ChartCanvas kind="line" labels={labels} series={ruleSeries} height={260} />}</section>
      <div className="grid-half"><section className="panel"><div className="pt"><h2>Event types</h2></div><Ranks data={d?.types || {}} empty="None." /></section><section className="panel"><div className="pt"><h2>Most active accounts</h2></div><Ranks data={d?.usernames || {}} empty="None." /></section></div>
      <div className="grid-half"><section className="panel"><div className="pt"><h2>Top source addresses</h2></div><Ranks data={d?.sources || {}} empty="None." /></section><section className="panel"><div className="pt"><h2>Most active hosts</h2></div><Ranks data={d?.hosts || {}} empty="None." /></section></div>
    </>
  );
}

function Rules({ ctx }: any) {
  const [rules, setRules] = useState<any[]>([]);
  const load = useCallback(async () => { try { setRules(await api.rules()); } catch (e: any) { ctx.notify(e.message, true); } }, []);
  useEffect(() => { load(); }, [load]);
  const toggle = async (r: any) => { try { await api.updateRule(r.code, { enabled: !r.enabled }); ctx.notify(`${r.code} ${!r.enabled ? "enabled" : "disabled"}.`); load(); } catch (e: any) { ctx.notify(e.message, true); } };
  return (
    <>
      <div className="head"><div><h1>Detection rules</h1><p>Deterministic rule catalog and configuration.</p></div></div>
      <div className="grid-half">{rules.map((r) => (
        <article className="panel" key={r.code} style={{ padding: 20 }}>
          <div className="row" style={{ justifyContent: "space-between" }}><span style={{ color: "var(--accent)", fontWeight: 700 }}>{r.code}</span><Badge value={r.enabled ? "enabled" : "disabled"} /></div>
          <h2 style={{ margin: "10px 0 6px", fontSize: 18 }}>{r.name}</h2><p className="muted">{r.description}</p>
          <div className="row" style={{ marginTop: 12 }}><Badge value={r.severity} />{ctx.me.admin && <button className="ghost" onClick={() => toggle(r)}>{r.enabled ? "Disable" : "Enable"}</button>}</div>
          <pre style={{ background: "#0a1420", padding: 14, borderRadius: 12, marginTop: 14, fontSize: 12 }}>{JSON.stringify(r.config, null, 2)}</pre>
        </article>))}</div>
    </>
  );
}

function Status() {
  const [d, setD] = useState<any>(null);
  useEffect(() => { api.overview("24").then(setD).catch(() => {}); }, []);
  return (
    <>
      <div className="head"><div><h1>System status</h1><p>Service readiness and workspace totals.</p></div></div>
      <section className="panel"><div className="pt"><h2>Service readiness</h2></div>
        <div style={{ padding: "0 20px 18px" }}>{[["FastAPI backend", d ? "Online" : "Checking"], ["PostgreSQL connection", d ? "Connected" : "Checking"]].map(([k, v]) => (
          <div key={k} className="rank" style={{ gridTemplateColumns: "1fr auto" }}><span>{k}</span><b style={{ color: "var(--accent)" }}>{v}</b></div>))}</div></section>
      <section className="panel"><div className="pt"><h2>Workspace snapshot</h2></div>
        <div className="dl" style={{ padding: 20 }}>{Object.entries({ Version: "0.8.0", "Active rules": d?.active_rules, "Security events": d?.events, "Security alerts": d?.alerts }).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{String(v ?? "—")}</dd></div>)}</div></section>
    </>
  );
}

const ROLES = ["owner", "admin", "analyst", "viewer"];

function UsersPage({ ctx }: any) {
  const [rows, setRows] = useState<any[]>([]);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("analyst");
  const [resetFor, setResetFor] = useState<number | null>(null);
  const [resetPassword, setResetPassword] = useState("");
  const [edits, setEdits] = useState<Record<number, { role: string; active: boolean }>>({});
  const load = useCallback(async () => {
    try { setRows(await api.users() as any[]); } catch (e: any) { ctx.notify(e.message, true); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const run = async (fn: () => Promise<any>, message: string) => {
    try { await fn(); ctx.notify(message); await load(); }
    catch (e: any) { ctx.notify(e.message, true); }
  };
  return (
    <>
      <div className="head"><div><h1>Users</h1><p>Create accounts and assign platform roles.</p></div></div>
      <section className="panel"><div className="pt"><h2>Create account</h2><span>12+ character temporary password</span></div>
        <form className="filter-form" onSubmit={(e) => {
          e.preventDefault();
          run(() => api.createUser({ username, password, role }), `Account ${username} created.`).then(() => { setUsername(""); setPassword(""); });
        }}>
          <label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} required maxLength={128} /></label>
          <label>Temporary password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={12} required /></label>
          <label>Role<select value={role} onChange={(e) => setRole(e.target.value)}>{ROLES.map((r) => <option key={r} value={r}>{r}</option>)}</select></label>
          <button className="primary" type="submit">Create account</button>
        </form>
      </section>
      <section className="panel"><div className="pt"><h2>Accounts</h2><span>{rows.length} total</span></div>
        <div className="table-responsive"><table><thead><tr><th>User</th><th>Role</th><th>Active</th><th>Created</th><th>Last login</th><th>Actions</th></tr></thead>
          <tbody>{rows.map((u) => {
            const edit = edits[u.id] || { role: u.role, active: u.active };
            return <tr key={u.id}>
              <td><b>{u.username}</b></td>
              <td><Badge value={u.role === "owner" ? "critical" : u.role === "admin" ? "high" : u.role === "analyst" ? "medium" : "info"} />{u.role}</td>
              <td>{u.active ? "Yes" : "No"}</td>
              <td>{u.created_at?.slice(0, 10)}</td>
              <td>{u.last_login?.slice(0, 16).replace("T", " ") || "—"}</td>
              <td><div className="row">
                <select value={edit.role} onChange={(e) => setEdits({ ...edits, [u.id]: { ...edit, role: e.target.value } })}>{ROLES.map((r) => <option key={r}>{r}</option>)}</select>
                <select value={String(edit.active)} onChange={(e) => setEdits({ ...edits, [u.id]: { ...edit, active: e.target.value === "true" } })}><option value="true">Active</option><option value="false">Inactive</option></select>
                <button className="ghost" onClick={() => run(() => api.editUser(u.id, edit), `Saved ${u.username}.`)}>Save</button>
                <button className="ghost" onClick={() => setResetFor(resetFor === u.id ? null : u.id)}>Reset password</button>
              </div>
              {resetFor === u.id && <div className="row" style={{ marginTop: 8 }}>
                <input type="password" placeholder="New temporary password" value={resetPassword} onChange={(e) => setResetPassword(e.target.value)} minLength={12} />
                <button className="primary" onClick={() => run(() => api.resetUser(u.id, resetPassword), `Password reset for ${u.username}.`).then(() => { setResetFor(null); setResetPassword(""); })}>Set password</button>
              </div>}</td>
            </tr>;
          })}</tbody></table></div>
      </section>
    </>
  );
}

function AuditPage() {
  const [rows, setRows] = useState<any[]>([]);
  useEffect(() => { api.audit().then((r) => setRows(r as any[])).catch(() => {}); }, []);
  return (<><div className="head"><div><h1>Audit log</h1><p>Operator and system actions.</p></div></div>
    <section className="panel"><div className="table-responsive"><table><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Outcome</th></tr></thead>
      <tbody>{rows.map((a) => <tr key={a.id}><td>{a.occurred_at.slice(5, 16).replace("T", " ")}</td><td>{a.actor || "—"}</td><td>{a.action}</td><td>{a.target}</td><td><Badge value={a.outcome === "success" ? "resolved" : "high"} />{a.outcome}</td></tr>)}</tbody></table></div></section></>);
}

function Profile({ ctx }: any) {
  const [p, setP] = useState<any>(null);
  const [activity, setActivity] = useState<any[]>([]);
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try { setP(await api.profile()); setActivity(await api.profileActivity()); }
    catch (e: any) { ctx.notify(e.message, true); }
  }, []);
  useEffect(() => { load(); }, [load]);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== confirm) { ctx.notify("New passwords do not match.", true); return; }
    setBusy(true);
    try {
      await api.changePassword(current, password);
      ctx.notify("Password updated.");
      setCurrent(""); setPassword(""); setConfirm("");
    } catch (err: any) { ctx.notify(err.message, true); } finally { setBusy(false); }
  };
  return (
    <>
      <div className="head"><div><h1>Your profile</h1><p>Account details, security settings and recent activity.</p></div></div>
      <section className="hero">
        <div className="banner" />
        <div className="identity">
          <span className="avatar-xl">{p?.username?.[0]?.toUpperCase() || "?"}</span>
          <div><h2>{p?.username || "—"}</h2>
            <p>{p?.role} · {p?.active ? "Active" : "Inactive"}{p?.force_change ? " · password change required" : ""}</p></div>
        </div>
        <div className="stat-lite">
          <div><dt>Role</dt><dd>{p?.role || "—"}</dd></div>
          <div><dt>Created</dt><dd>{p?.created_at?.slice(0, 10) || "—"}</dd></div>
          <div><dt>Last login</dt><dd>{p?.last_login?.slice(0, 16).replace("T", " ") || "—"}</dd></div>
        </div>
      </section>
      <div className="grid-half">
        <section className="panel"><div className="pt"><h2>Change password</h2><span>Minimum 12 characters</span></div>
          <form className="pform" onSubmit={submit}>
            <label>Current password<input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" required /></label>
            <label>New password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={12} autoComplete="new-password" required /></label>
            <label>Confirm new password<input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} minLength={12} autoComplete="new-password" required /></label>
            <button className="primary" disabled={busy}>{busy ? "Updating…" : "Update password"}</button>
          </form>
          <div className="stat-lite" style={{ gridTemplateColumns: "1fr", paddingTop: 0 }}>
            <div><dt>Session policy</dt><dd>30-minute idle timeout · 8-hour absolute lifetime</dd></div>
            <div><dt>Role permissions</dt><dd>{p?.role === "owner" ? "Full control, owners/user management, rules and audit" : p?.role === "admin" ? "Application control, user management, rules and audit" : p?.role === "analyst" ? "Investigate alerts, acknowledge and resolve" : "Read-only access to events, alerts and rules"}</dd></div>
          </div>
        </section>
        <section className="panel"><div className="pt"><h2>Recent activity</h2><span>{activity.length} records</span></div>
          <div className="table-responsive"><table><thead><tr><th>Time</th><th>Action</th><th>Target</th><th>Outcome</th></tr></thead>
            <tbody>{activity.map((a, i) => <tr key={i}><td>{a.occurred_at.slice(5, 16).replace("T", " ")}</td><td>{a.action}</td><td>{a.target}</td><td><span className={`badge b-${a.outcome === "success" ? "resolved" : "high"}`}>{a.outcome}</span></td></tr>)}</tbody></table></div>
          {!activity.length && <p className="empty">No recorded activity yet.</p>}
        </section>
      </div>
    </>
  );
}

/* ---------- shared ---------- */
function Pager({ data, params, setParams }: any) {
  return (
    <div className="row" style={{ justifyContent: "flex-end", padding: 14 }}>
      <button className="ghost" disabled={!params.offset} onClick={() => setParams((p: any) => ({ ...p, offset: Math.max(0, (p.offset || 0) - (p.limit || 25)) }))}>Previous</button>
      <span className="muted">{(params.offset || 0) + 1}–{Math.min((params.offset || 0) + (params.limit || 25), data.total)} of {data.total}</span>
      <button className="ghost" disabled={(params.offset || 0) + (params.limit || 25) >= data.total} onClick={() => setParams((p: any) => ({ ...p, offset: (p.offset || 0) + (p.limit || 25) }))}>Next</button>
    </div>
  );
}
function Drawer({ title, children, onClose }: any) {
  return (
    <div className="drawer" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="sheet"><div className="row" style={{ justifyContent: "space-between" }}><h2 style={{ margin: 0 }}>{title}</h2><button className="ghost" onClick={onClose}><X size={15} /> Close</button></div>{children}</div>
    </div>
  );
}
