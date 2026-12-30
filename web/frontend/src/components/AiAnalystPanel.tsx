import { useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Bot,
  Layers,
  Send,
  ShieldCheck,
  Target,
  X,
} from "lucide-react";
import { api, fmtNum, fmtUsd } from "../api";
import type { CopilotChartAction, CopilotResponse, PositionSizing, StockV2Analysis } from "../types";

export type PanelTab = "summary" | "plan" | "copilot" | "mtf";

interface ChatMsg {
  role: "user" | "assistant";
  text: string;
  bullets?: string[];
  tools?: string[];
}

interface Props {
  ticker: string;
  timeframe: string;
  analysis: StockV2Analysis | null;
  loading: boolean;
  showTradePlanOnChart: boolean;
  onToggleTradePlanOnChart: (next: boolean) => void;
  onChartActions: (actions: CopilotChartAction[]) => void;
  onAlertCreated: () => void;
  onClose?: () => void;
}

const COPILOT_SUGGESTIONS = [
  "Why is this bearish or bullish?",
  "Where is the strongest support?",
  "Draw the trendline",
  "Show breakout setup",
  "Calculate position size with $100 risk budget",
  "Backtest this over 5 years",
  "Create an alert when resistance breaks",
];

function toneBadge(tone: string): string {
  if (tone === "positive") return "badge-positive";
  if (tone === "negative") return "badge-negative";
  if (tone === "accent") return "badge-accent";
  if (tone === "warning") return "badge-warning";
  return "badge-neutral";
}

function renderBoldText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((p, i) =>
    p.startsWith("**") && p.endsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : <span key={i}>{p}</span>
  );
}

export function AiAnalystPanel({
  ticker,
  timeframe,
  analysis,
  loading,
  showTradePlanOnChart,
  onToggleTradePlanOnChart,
  onChartActions,
  onAlertCreated,
  onClose,
}: Props) {
  const [tab, setTab] = useState<PanelTab>("summary");
  const [accountSize, setAccountSize] = useState("10000");
  const [riskBudget, setRiskBudget] = useState("100");
  const [customSizing, setCustomSizing] = useState<PositionSizing | null>(null);
  const [sizingBusy, setSizingBusy] = useState(false);

  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: "assistant",
      text: "Ask anything about the active chart. I call verified backend tools — never invented numbers.",
    },
  ]);

  async function sendCopilot(promptText: string) {
    const clean = promptText.trim();
    if (!clean || chatBusy) return;
    setChatInput("");
    setMessages((prev) => [...prev, { role: "user", text: clean }]);
    setChatBusy(true);
    try {
      const res: CopilotResponse = await api.copilotChat({
        ticker,
        timeframe,
        message: clean,
        risk_budget: Number(riskBudget) || 100,
        account_size: Number(accountSize) || 10000,
      });
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: res.reply, bullets: res.bullets, tools: res.tools_called },
      ]);
      if (res.chart_actions?.length) {
        onChartActions(res.chart_actions);
      }
      if (res.created_alert) {
        onAlertCreated();
      }
      if (res.position_sizing) {
        setCustomSizing(res.position_sizing);
      }
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: `Error: ${String(e).replace(/^Error:\s*/i, "")}` },
      ]);
    } finally {
      setChatBusy(false);
    }
  }

  async function recalcSizing() {
    if (!analysis?.trade_plan) return;
    setSizingBusy(true);
    try {
      const s = await api.positionSize({
        entry_price: analysis.trade_plan.entry_zone.mid,
        stop_price: analysis.trade_plan.stop_loss,
        risk_budget_usd: Number(riskBudget) || 100,
        account_size_usd: Number(accountSize) || 10000,
      });
      setCustomSizing(s);
    } catch {
      /* ignore */
    } finally {
      setSizingBusy(false);
    }
  }

  const tp = analysis?.trade_plan;
  const sc = analysis?.setup_scoring;
  const activeSizing = customSizing || tp?.position_sizing || null;

  return (
    <aside className="v2-ai-panel" aria-label="AI Analyst Panel">
      <div className="v2-panel-head">
        <div className="v2-panel-tabs" role="tablist" aria-label="Analyst tabs">
          <button type="button" role="tab" aria-selected={tab === "summary"} className="v2-tab-btn" onClick={() => setTab("summary")}>
            <BarChart3 size={13} aria-hidden="true" /> Summary
          </button>
          <button type="button" role="tab" aria-selected={tab === "plan"} className="v2-tab-btn" onClick={() => setTab("plan")}>
            <Target size={13} aria-hidden="true" /> Plan
          </button>
          <button type="button" role="tab" aria-selected={tab === "copilot"} className="v2-tab-btn" onClick={() => setTab("copilot")}>
            <Bot size={13} aria-hidden="true" /> Copilot
          </button>
          <button type="button" role="tab" aria-selected={tab === "mtf"} className="v2-tab-btn" onClick={() => setTab("mtf")}>
            <Layers size={13} aria-hidden="true" /> MTF
          </button>
        </div>
        {onClose && (
          <button type="button" className="tv-icon-btn" title="Collapse AI Panel" aria-label="Collapse AI Panel" onClick={onClose}>
            <X size={14} aria-hidden="true" />
          </button>
        )}
      </div>

      <div className="v2-panel-body">
        {loading && !analysis && <div className="card-sub" style={{ padding: 12 }}>Running 6-module AI research…</div>}

        {/* ===== TAB 1: STRUCTURED AI ANALYSIS + 8-FACTOR SCORE + 6 MODULES ===== */}
        {tab === "summary" && analysis && (
          <div className="v2-stack">
            <div className="v2-section">
              <div className="v2-sec-title">
                <span>{analysis.ticker} — AI Analysis</span>
                <span className="card-sub mono">{analysis.timeframe}</span>
              </div>
              <table className="v2-analysis-table">
                <tbody>
                  {analysis.lead_table.map((row) => (
                    <tr key={row.field}>
                      <th>{row.field}</th>
                      <td>
                        {row.field === "Setup status" || row.field === "AI action" || row.field === "Primary trend" ? (
                          <span className={`badge ${toneBadge(row.tone)}`}>{row.result}</span>
                        ) : (
                          <span className="mono">{row.result}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {sc && (
              <div className="v2-section">
                <div className="v2-sec-title">
                  <span>Setup Score Breakdown</span>
                  <strong className="mono">{sc.total_score} / {sc.max_score}</strong>
                </div>
                <div className="v2-score-list">
                  {sc.components.map((c) => {
                    const pct = Math.max(0, Math.min(100, (c.points / c.max_points) * 100));
                    return (
                      <div key={c.name} className="v2-score-row" title={c.reason}>
                        <div className="v2-score-top">
                          <span>{c.name}</span>
                          <span className="mono">{c.points}/{c.max_points}</span>
                        </div>
                        <div className="v2-score-track">
                          <div className="v2-score-fill" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="card-sub" style={{ fontSize: 10.5, marginTop: 4 }}>{sc.disclaimer}</div>
              </div>
            )}

            {(analysis.conflicting_evidence.length > 0 || analysis.missing_data.length > 0) && (
              <div className="v2-section">
                <div className="v2-sec-title" style={{ color: "var(--warning)" }}>
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                    <AlertTriangle size={12} aria-hidden="true" /> Conflicts &amp; Gaps
                  </span>
                </div>
                <ul className="v2-compact-list">
                  {analysis.conflicting_evidence.map((c, i) => <li key={`c-${i}`}>{c}</li>)}
                  {analysis.missing_data.map((m, i) => <li key={`m-${i}`} className="card-sub">{m}</li>)}
                </ul>
              </div>
            )}

            <div className="v2-section">
              <div className="v2-sec-title"><span>6-Module Research</span></div>
              {Object.entries(analysis.modules).map(([key, mod]: [string, any]) => (
                <details key={key} className="v2-mini-disc">
                  <summary>{mod.title}</summary>
                  <div className="v2-mini-disc-body">
                    <div className="card-sub">{mod.summary}</div>
                    {mod.metrics && (
                      <div className="v2-kv">
                        {Object.entries(mod.metrics).map(([mk, mv]) => (
                          <div key={mk} className="v2-kv-row">
                            <span>{mk}</span>
                            <strong className="mono">{String(mv)}</strong>
                          </div>
                        ))}
                      </div>
                    )}
                    {Array.isArray(mod.items) && mod.items.length > 0 && (
                      <ul className="v2-compact-list">
                        {mod.items.map((n: any, idx: number) => (
                          <li key={idx}>
                            {n.link ? (
                              <a href={n.link} target="_blank" rel="noreferrer">{n.title}</a>
                            ) : (
                              <span>{n.title}</span>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </details>
              ))}
            </div>
          </div>
        )}

        {/* ===== TAB 2: AUTOMATIC CONDITIONAL TRADE PLAN & POSITION SIZING ===== */}
        {tab === "plan" && tp && (
          <div className="v2-stack">
            <div className="v2-section">
              <div className="v2-sec-title">
                <span>{tp.setup_name}</span>
                <span className={`badge ${toneBadge(tp.status_tone)}`}>{tp.direction}</span>
              </div>
              <button
                type="button"
                className={`btn btn-sm ${showTradePlanOnChart ? "btn-primary" : ""}`}
                style={{ width: "100%", justifyContent: "center", marginBottom: 8 }}
                onClick={() => onToggleTradePlanOnChart(!showTradePlanOnChart)}
              >
                <Target size={13} aria-hidden="true" />
                {showTradePlanOnChart ? "Hide Trade Plan Zones" : "Show Entry / Risk / Reward on Chart"}
              </button>
              <div className="v2-kv">
                <div className="v2-kv-row"><span>Entry Zone</span><strong className="mono" style={{ color: "#3B82F6" }}>{fmtUsd(tp.entry_zone.low)}–{fmtUsd(tp.entry_zone.high)}</strong></div>
                <div className="v2-kv-row"><span>Stop Loss</span><strong className="mono neg">{fmtUsd(tp.stop_loss)}</strong></div>
                <div className="v2-kv-row"><span>TP1 / TP2 / TP3</span><strong className="mono pos">{fmtUsd(tp.take_profit_1)} / {fmtUsd(tp.take_profit_2)} / {fmtUsd(tp.take_profit_3)}</strong></div>
                <div className="v2-kv-row"><span>R:R Ratios</span><strong className="mono">{tp.rr_ratios.tp1}x / {tp.rr_ratios.tp2}x / {tp.rr_ratios.tp3}x</strong></div>
                <div className="v2-kv-row"><span>Hold Horizon</span><span>{tp.holding_period}</span></div>
              </div>
              <div className="card-sub" style={{ marginTop: 6 }}>
                <strong>Confirmation:</strong> {tp.entry_confirmation}
              </div>
              <div className="card-sub" style={{ marginTop: 3 }}>
                <strong>Invalidation:</strong> {tp.invalidation}
              </div>
            </div>

            <div className="v2-section">
              <div className="v2-sec-title"><span>Position Sizing Calculator</span></div>
              <div className="v2-calc-row">
                <label>
                  <span>Account ($)</span>
                  <input className="input" type="number" min="100" value={accountSize} onChange={(e) => setAccountSize(e.target.value)} />
                </label>
                <label>
                  <span>Risk ($)</span>
                  <input className="input" type="number" min="1" value={riskBudget} onChange={(e) => setRiskBudget(e.target.value)} />
                </label>
              </div>
              <button type="button" className="btn btn-sm" style={{ width: "100%", justifyContent: "center", marginTop: 6 }} disabled={sizingBusy} onClick={recalcSizing}>
                <ShieldCheck size={12} aria-hidden="true" /> {sizingBusy ? "Calculating…" : "Recalculate Size"}
              </button>
              {activeSizing && (
                <div className="v2-kv" style={{ marginTop: 8 }}>
                  <div className="v2-kv-row"><span>Shares</span><strong className="mono">{activeSizing.shares}</strong></div>
                  <div className="v2-kv-row"><span>Position Value</span><strong className="mono">{fmtUsd(activeSizing.position_value_usd)}</strong></div>
                  <div className="v2-kv-row"><span>Max Planned Loss</span><strong className="mono neg">{fmtUsd(activeSizing.max_planned_loss_usd)}</strong></div>
                  <div className="v2-kv-row"><span>Allocation</span><strong className="mono">{fmtNum(activeSizing.account_allocation_pct, 1)}%</strong></div>
                </div>
              )}
            </div>

            <div className="v2-section">
              <div className="v2-sec-title"><span>Conditional Scenarios</span></div>
              {(["bullish", "bearish", "neutral"] as const).map((k) => {
                const s = tp.scenarios[k];
                return (
                  <details key={k} className="v2-mini-disc" open={k === "bullish"}>
                    <summary>{s.title}</summary>
                    <div className="v2-mini-disc-body card-sub">
                      <div><strong>Trigger:</strong> {s.what_must_happen}</div>
                      <div><strong>Confirm:</strong> {s.confirmation}</div>
                      <div><strong>Invalidates:</strong> {s.invalidation}</div>
                      <div><strong>Monitor:</strong> {s.action_to_monitor}</div>
                    </div>
                  </details>
                );
              })}
            </div>
          </div>
        )}

        {/* ===== TAB 3: TOOL-CONNECTED AI CHART COPILOT ===== */}
        {tab === "copilot" && (
          <div className="v2-copilot-wrap">
            <div className="v2-chip-scroll">
              {COPILOT_SUGGESTIONS.map((q) => (
                <button key={q} type="button" className="btn-chip" style={{ fontSize: 11, padding: "3px 8px" }} onClick={() => sendCopilot(q)}>
                  {q}
                </button>
              ))}
            </div>
            <div className="v2-chat-log">
              {messages.map((m, i) => (
                <div key={i} className={`v2-chat-msg ${m.role === "user" ? "is-user" : "is-ai"}`}>
                  <div>{renderBoldText(m.text)}</div>
                  {m.bullets && m.bullets.length > 0 && (
                    <ul className="v2-compact-list" style={{ marginTop: 4 }}>
                      {m.bullets.map((b, bi) => <li key={bi}>{renderBoldText(b)}</li>)}
                    </ul>
                  )}
                  {m.tools && m.tools.length > 0 && (
                    <div className="v2-tool-row">
                      {m.tools.map((t) => (
                        <code key={t} className="v2-tool-chip">{t}()</code>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {chatBusy && <div className="card-sub">Running validated tools…</div>}
            </div>
            <form
              className="v2-chat-form"
              onSubmit={(e) => {
                e.preventDefault();
                sendCopilot(chatInput);
              }}
            >
              <input
                id="copilot-input"
                className="input"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder={`Ask Copilot about ${ticker}…`}
                autoComplete="off"
              />
              <button type="submit" className="btn btn-primary btn-sm" disabled={chatBusy || !chatInput.trim()} aria-label="Send to AI Copilot">
                <Send size={13} aria-hidden="true" />
              </button>
            </form>
          </div>
        )}

        {/* ===== TAB 4: MULTI-TIMEFRAME ALIGNMENT ===== */}
        {tab === "mtf" && analysis?.mtf_alignment && (
          <div className="v2-stack">
            <div className="v2-section">
              <div className="v2-sec-title">
                <span>Higher-Timeframe Alignment</span>
                <span className={`badge ${toneBadge(analysis.mtf_alignment.overall_verdict?.toLowerCase().includes("bull") ? "positive" : analysis.mtf_alignment.overall_verdict?.toLowerCase().includes("bear") ? "negative" : "warning")}`}>
                  {analysis.mtf_alignment.overall_verdict}
                </span>
              </div>
              <div className="card-sub">{analysis.mtf_alignment.plain_summary}</div>
            </div>
            {(analysis.mtf_alignment.timeframes || []).map((tf: any) => (
              <div key={tf.timeframe} className="v2-section">
                <div className="v2-sec-title">
                  <strong className="mono">{tf.timeframe} · {tf.role}</strong>
                  <span className={`badge ${toneBadge(tf.bias_label?.toLowerCase().includes("bull") ? "positive" : tf.bias_label?.toLowerCase().includes("bear") ? "negative" : "warning")}`}>
                    {tf.bias_label}
                  </span>
                </div>
                {tf.available && (
                  <div className="v2-kv">
                    <div className="v2-kv-row"><span>Close / RSI</span><strong className="mono">{fmtUsd(tf.close)} · {fmtNum(tf.rsi_14, 1)}</strong></div>
                    <div className="v2-kv-row"><span>EMA Align</span><span className="mono">{String(tf.ema_alignment || "").replace("_", " ")}</span></div>
                    <div className="v2-kv-row"><span>Support / Res</span><span className="mono">{fmtUsd(tf.support)} / {fmtUsd(tf.resistance)}</span></div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}
