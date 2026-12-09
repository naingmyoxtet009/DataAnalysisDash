import React, { useCallback, useEffect, useState } from "react";
import { Pause, Play, RefreshCw, Zap } from "lucide-react";
import { YomaBarChart } from "./components/YomaBarChart";

function getDefaultDates() {
  const to = new Date();
  const from = new Date();
  from.setDate(to.getDate() - 6);
  return {
    from: from.toISOString().slice(0, 10),
    to: to.toISOString().slice(0, 10),
  };
}

function pct(part, total) {
  if (!total) return "0.0%";
  return `${((part / total) * 100).toFixed(1)}%`;
}

function channelLabel(channelType) {
  if (channelType === "ai_only") return { text: "AI-Only", cls: "badge-ai" };
  if (channelType === "handed_over")
    return { text: "Handed Over", cls: "badge-handed" };
  return { text: "Human-Only", cls: "badge-human" };
}

function statusLabel(status) {
  if (status === "resolved") return { text: "Resolved", cls: "badge-resolved" };
  if (status === "active_human")
    return { text: "Active (Human)", cls: "badge-handed" };
  return { text: "Active (AI)", cls: "badge-ai" };
}

export default function App() {
  const defaults = getDefaultDates();
  const [fromInput, setFromInput] = useState(defaults.from);
  const [toInput, setToInput] = useState(defaults.to);
  const [appliedRange, setAppliedRange] = useState(defaults);

  const [analytics, setAnalytics] = useState(null);
  const [recentData, setRecentData] = useState({
    conversations: [],
    recent_events: [],
  });
  const [simStatus, setSimStatus] = useState({
    running: true,
    interval_seconds: 5,
    total_ticks: 0,
  });
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const fetchDashboardData = useCallback(async (range, showSpinner = false) => {
    if (showSpinner) setLoading(true);
    try {
      const qs = `from=${encodeURIComponent(range.from)}&to=${encodeURIComponent(
        range.to
      )}`;
      const [analyticsRes, convRes, simRes] = await Promise.all([
        fetch(`/api/analytics?${qs}`),
        fetch(`/api/conversations?${qs}&limit=10`),
        fetch("/api/simulation/status"),
      ]);

      if (!analyticsRes.ok) {
        const errBody = await analyticsRes.json().catch(() => ({}));
        throw new Error(errBody.detail || "Failed to load analytics");
      }

      const [aJson, cJson, sJson] = await Promise.all([
        analyticsRes.json(),
        convRes.json(),
        simRes.json(),
      ]);

      setAnalytics(aJson);
      setRecentData(cJson);
      setSimStatus(sJson);
      setError("");
    } catch (err) {
      setError(err.message || "Unable to connect to analytics service.");
    } finally {
      if (showSpinner) setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchDashboardData(appliedRange, true);
  }, [appliedRange, fetchDashboardData]);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const timer = setInterval(() => {
      fetchDashboardData(appliedRange, false);
    }, 5000);
    return () => clearInterval(timer);
  }, [autoRefresh, appliedRange, fetchDashboardData]);

  const handleLoadAnalytics = (e) => {
    e.preventDefault();
    setAppliedRange({ from: fromInput, to: toInput });
  };

  const handleToggleSim = async () => {
    const res = await fetch("/api/simulation/toggle", { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setSimStatus(data);
    }
  };

  const handleStepSim = async () => {
    const res = await fetch("/api/simulation/step", { method: "POST" });
    if (res.ok) {
      await fetchDashboardData(appliedRange, false);
    }
  };

  const summary = analytics?.summary || {
    unique_conversations: 0,
    ai_conversations: 0,
    human_conversations: 0,
    ai_only_conversations: 0,
    handed_over_conversations: 0,
    human_only_conversations: 0,
    resolved_handoffs: 0,
    resolved_conversations: 0,
  };

  const daily = analytics?.daily || [];
  const maxAi = Math.max(0, ...daily.map((d) => d.ai));
  const maxHuman = Math.max(0, ...daily.map((d) => d.human));
  const maxTrend = Math.max(maxAi, maxHuman);

  return (
    <div className="page-shell">
      <header className="portal-header">
        <div className="portal-brand">
          <span className="brand-dot" />
          <h1 className="portal-title">Yoma Admin Portal · Conversation Analytics</h1>
        </div>

        <div className="sim-controls">
          <span className="sim-pill">
            <span
              className={`sim-indicator ${simStatus.running ? "" : "paused"}`}
            />
            {simStatus.running
              ? `Live Simulation (${simStatus.interval_seconds}s)`
              : "Simulation Paused"}
          </span>
          <button
            type="button"
            className="btn-outline"
            onClick={handleToggleSim}
          >
            {simStatus.running ? <Pause size={13} /> : <Play size={13} />}
            {simStatus.running ? "Pause" : "Resume"}
          </button>
          <button type="button" className="btn-outline" onClick={handleStepSim}>
            <Zap size={13} />
            Simulate Event
          </button>
        </div>
      </header>

      <form className="filter-bar" onSubmit={handleLoadAnalytics}>
        <div className="date-field">
          <label htmlFor="from-date">From (UTC)</label>
          <input
            id="from-date"
            type="date"
            value={fromInput}
            onChange={(e) => setFromInput(e.target.value)}
            required
          />
        </div>
        <div className="date-field">
          <label htmlFor="to-date">Through (UTC)</label>
          <input
            id="to-date"
            type="date"
            value={toInput}
            onChange={(e) => setToInput(e.target.value)}
            required
          />
        </div>
        <button type="submit" className="btn-primary" disabled={loading}>
          {loading ? "Loading..." : "Load Analytics"}
        </button>
      </form>

      <div className="period-meta">
        <span>
          {analytics?.period?.from || appliedRange.from} through{" "}
          {analytics?.period?.to || appliedRange.to} · UTC. Handed-over
          conversations count in both AI and Human totals, and once in Unique.
        </span>
        <label className="auto-refresh-toggle">
          <input
            type="checkbox"
            checked={autoRefresh}
            onChange={(e) => setAutoRefresh(e.target.checked)}
          />
          <RefreshCw size={12} />
          Auto-refresh (5s)
        </label>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {/* 4x2 KPI Cards */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Total unique conversations</div>
          <div className="kpi-value">{summary.unique_conversations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Total AI conversations</div>
          <div className="kpi-value">{summary.ai_conversations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Total human conversations</div>
          <div className="kpi-value">{summary.human_conversations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Handed-over conversations</div>
          <div className="kpi-value">{summary.handed_over_conversations}</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">AI-only conversations</div>
          <div className="kpi-value">{summary.ai_only_conversations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Human-only conversations</div>
          <div className="kpi-value">{summary.human_only_conversations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Resolved conversations</div>
          <div className="kpi-value">{summary.resolved_conversations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Resolved handoffs</div>
          <div className="kpi-value">{summary.resolved_handoffs}</div>
        </div>
      </section>

      {/* Lower 2x2 Grid */}
      <section className="analysis-grid">
        <div className="yoma-panel">
          <h2 className="yoma-panel-title">Conversation analysis</h2>
          <p className="yoma-panel-desc">
            Breakdown of unique conversations in the selected UTC period.
            Conversations that start with AI and transfer to a human agent are
            tracked under handed-over so unique totals remain deduplicated.
          </p>
          <table className="yoma-table">
            <thead>
              <tr>
                <th>Measure</th>
                <th className="num">Count</th>
                <th className="num">Share</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>AI-only conversations</td>
                <td className="num">{summary.ai_only_conversations}</td>
                <td className="num">
                  {pct(summary.ai_only_conversations, summary.unique_conversations)}
                </td>
              </tr>
              <tr>
                <td>Human-only conversations</td>
                <td className="num">{summary.human_only_conversations}</td>
                <td className="num">
                  {pct(
                    summary.human_only_conversations,
                    summary.unique_conversations
                  )}
                </td>
              </tr>
              <tr>
                <td>Handed-over (AI → Human)</td>
                <td className="num">{summary.handed_over_conversations}</td>
                <td className="num">
                  {pct(
                    summary.handed_over_conversations,
                    summary.unique_conversations
                  )}
                </td>
              </tr>
              <tr>
                <td>Resolved conversations</td>
                <td className="num">{summary.resolved_conversations}</td>
                <td className="num">
                  {pct(summary.resolved_conversations, summary.unique_conversations)}
                </td>
              </tr>
              <tr>
                <td>Handoff resolution rate</td>
                <td className="num">{summary.resolved_handoffs}</td>
                <td className="num">
                  {pct(
                    summary.resolved_handoffs,
                    summary.handed_over_conversations
                  )}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <YomaBarChart
          title="Daily AI conversations"
          daily={daily}
          datasets={[
            {
              key: "ai",
              label: "AI Conversations",
              color: "#c8102e",
              hoverColor: "#9f1224",
            },
          ]}
          caption={`AI-participated conversations · Maximum daily value: ${maxAi}. Missing values are zero.`}
        />

        <YomaBarChart
          title="Daily human conversations"
          daily={daily}
          datasets={[
            {
              key: "human",
              label: "Human Conversations",
              color: "#c8102e",
              hoverColor: "#9f1224",
            },
          ]}
          caption={`Human-participated conversations · Maximum daily value: ${maxHuman}. Missing values are zero.`}
        />

        <YomaBarChart
          title="Daily AI vs. human trend"
          daily={daily}
          showLegend
          datasets={[
            {
              key: "ai",
              label: "AI",
              color: "#c8102e",
              hoverColor: "#9f1224",
            },
            {
              key: "human",
              label: "Human",
              color: "#374151",
              hoverColor: "#1f2937",
            },
          ]}
          caption={`Combined daily volume · Peak single-channel value: ${maxTrend}.`}
        />
      </section>

      {/* Live Database Activity Feed */}
      <section className="activity-section">
        <h2 className="yoma-panel-title">Recent conversation activity (live DB)</h2>
        <p className="yoma-panel-desc">
          Latest records updated by the background simulator in SQLite.
        </p>
        <table className="yoma-table">
          <thead>
            <tr>
              <th>Conversation ID</th>
              <th>Channel</th>
              <th>Status</th>
              <th>Topic</th>
              <th>Agent</th>
              <th className="num">Messages</th>
            </tr>
          </thead>
          <tbody>
            {recentData.conversations.map((c) => {
              const ch = channelLabel(c.channel_type);
              const st = statusLabel(c.status);
              return (
                <tr key={c.id}>
                  <td>
                    <code>{c.id}</code>
                  </td>
                  <td>
                    <span className={`badge ${ch.cls}`}>{ch.text}</span>
                  </td>
                  <td>
                    <span className={`badge ${st.cls}`}>{st.text}</span>
                  </td>
                  <td>{c.topic}</td>
                  <td>{c.agent_name || "AI Assistant"}</td>
                  <td className="num">{c.message_count}</td>
                </tr>
              );
            })}
            {recentData.conversations.length === 0 && (
              <tr>
                <td colSpan={6} style={{ textAlign: "center", color: "#6b7280" }}>
                  No conversations recorded in this date range.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
