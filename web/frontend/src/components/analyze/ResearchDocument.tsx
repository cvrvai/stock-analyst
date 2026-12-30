import { useState } from "react";
import { Check, Copy, ExternalLink, RefreshCw } from "lucide-react";
import { fmtPct, fmtUsd } from "../../api";
import { AnalysisComparison } from "./AnalysisComparison";
import { PropertyList } from "../ui/PropertyList";
import type { GeminiResearchReport, TradePlan } from "../../types";

interface Props {
  report: GeminiResearchReport;
  quantDirection?: string | null;
  quantConclusion?: string | null;
  agreementOverride?: "Aligned" | "Mixed" | "Conflicting" | "N/A";
  disagreementOverride?: string;
  scenarios?: TradePlan["scenarios"] | null;
  onRefresh?: () => void;
  onSelectTicker?: (ticker: string) => void;
}

function fmtCambodia(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return (
      new Intl.DateTimeFormat("en-US", {
        timeZone: "Asia/Phnom_Penh",
        year: "numeric",
        month: "short",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(iso)) + " ICT"
    );
  } catch {
    return iso;
  }
}

function reportToPlainText(r: GeminiResearchReport): string {
  const parts = [
    `${r.ticker ? `${r.ticker} — ` : ""}Gemini Research (${r.market_direction} · ${r.final_conclusion})`,
    `Data as of: ${r.market_data_as_of} | Horizon: ${r.horizon} | Model: ${r.model_name}`,
    "",
    "01. Executive summary",
    r.summary,
  ];
  if (r.technical_outlook) parts.push("", "03. Technical analysis", r.technical_outlook);
  if (r.fundamental_outlook) parts.push("", "04. Fundamental analysis", r.fundamental_outlook);
  if (r.news_catalysts) parts.push("", "05. News and catalysts", r.news_catalysts);
  if (r.main_opportunity) parts.push("", "06. Opportunities", r.main_opportunity);
  if (r.biggest_risk) parts.push("", "07. Key risks", r.biggest_risk);
  if (r.next_confirmation || r.what_would_change) {
    parts.push("", "10. Confirmation conditions", r.next_confirmation, r.what_would_change);
  }
  return parts.filter(Boolean).join("\n");
}

export function ResearchDocument({
  report,
  quantDirection,
  quantConclusion,
  agreementOverride,
  disagreementOverride,
  scenarios,
  onRefresh,
  onSelectTicker,
}: Props) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(reportToPlainText(report));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      /* ignore */
    }
  }

  const effQuantDir = quantDirection ?? report.quant_direction_at_time;
  const effQuantConc = quantConclusion ?? report.quant_conclusion_at_time;
  const effAgree = agreementOverride ?? report.agreement_status;
  const effReason = disagreementOverride ?? report.disagreement_reason;

  const outlookRows = [
    { label: "Reference price", value: fmtUsd(report.reference_price) },
    { label: "Key support", value: fmtUsd(report.key_support), tone: "positive" as const },
    { label: "Key resistance", value: fmtUsd(report.key_resistance), tone: "negative" as const },
    { label: "Target level", value: fmtUsd(report.target_price), tone: "positive" as const },
    { label: "Invalidation level", value: fmtUsd(report.invalidation_price), tone: "negative" as const },
  ].filter((x) => x.value !== "—");

  const originLabel =
    report.research_origin === "gemini_scheduled_automation"
      ? "Scheduled automation"
      : "Manual session";

  return (
    <article className="rdoc">
      <header className="rdoc-header">
        <div>
          <h2 className="rdoc-title">
            {report.ticker ? (
              onSelectTicker ? (
                <button
                  type="button"
                  className="btn-link"
                  style={{ fontSize: 24, fontWeight: 600 }}
                  onClick={() => onSelectTicker(report.ticker!)}
                >
                  {report.ticker}
                </button>
              ) : (
                report.ticker
              )
            ) : (
              "Market Report"
            )}{" "}
            — Gemini Research
          </h2>
          <div className="rdoc-meta">
            <span>Generated {fmtCambodia(report.generated_at_utc)}</span>
            <span>·</span>
            <span>Data as of {report.market_data_as_of}</span>
            <span>·</span>
            <span>{report.horizon} mode</span>
            <span>·</span>
            <span>{originLabel}</span>
            <span>·</span>
            <span>{report.model_name}</span>
          </div>
        </div>

        <div className="toolbar">
          <button type="button" className="btn btn-sm" onClick={handleCopy}>
            {copied ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
          {onRefresh && (
            <button type="button" className="btn btn-sm" onClick={onRefresh}>
              <RefreshCw size={13} aria-hidden="true" />
              <span>Refresh</span>
            </button>
          )}
        </div>
      </header>

      {/* Single clean Quant vs Gemini Comparison Table */}
      {report.ticker && effQuantDir && (
        <AnalysisComparison
          quantDirection={effQuantDir}
          quantAction={effQuantConc}
          geminiDirection={report.market_direction}
          geminiAction={report.final_conclusion}
          agreement={effAgree}
          explanation={effReason}
        />
      )}

      {/* 01. Executive summary */}
      <section className="rdoc-section">
        <h3 className="rdoc-h"><span className="rdoc-num">01.</span> Executive summary</h3>
        <p className="rdoc-p">{report.summary}</p>
      </section>

      {/* 02. Market outlook */}
      {outlookRows.length > 0 && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">02.</span> Market outlook</h3>
          <PropertyList rows={outlookRows} ariaLabel="Key research price levels" />
        </section>
      )}

      {/* 03. Technical analysis */}
      {report.technical_outlook && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">03.</span> Technical analysis</h3>
          <p className="rdoc-p">{report.technical_outlook}</p>
        </section>
      )}

      {/* 04. Fundamental analysis */}
      {report.fundamental_outlook && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">04.</span> Fundamental analysis</h3>
          <p className="rdoc-p">{report.fundamental_outlook}</p>
        </section>
      )}

      {/* 05. News and catalysts */}
      {report.news_catalysts && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">05.</span> News and catalysts</h3>
          <p className="rdoc-p">{report.news_catalysts}</p>
        </section>
      )}

      {/* 06. Opportunities */}
      {(report.main_opportunity || report.supporting_evidence.length > 0) && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">06.</span> Opportunities</h3>
          {report.main_opportunity && <p className="rdoc-p">{report.main_opportunity}</p>}
          {report.supporting_evidence.length > 0 && (
            <ul className="rdoc-list">
              {report.supporting_evidence.map((ev, i) => (
                <li key={i}>{ev}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* 07. Key risks */}
      {(report.biggest_risk || report.opposing_evidence.length > 0 || report.main_risks.length > 0) && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">07.</span> Key risks</h3>
          {report.biggest_risk && <p className="rdoc-p">{report.biggest_risk}</p>}
          {(report.opposing_evidence.length > 0 || report.main_risks.length > 0) && (
            <ul className="rdoc-list">
              {report.opposing_evidence.map((ev, i) => (
                <li key={`o-${i}`}>{ev}</li>
              ))}
              {report.main_risks.map((rk, i) => (
                <li key={`r-${i}`}>{rk}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* 08. Bullish scenario */}
      {scenarios?.bullish && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">08.</span> Bullish scenario</h3>
          <PropertyList
            rows={[
              { label: "Confirmation", value: scenarios.bullish.confirmation_level || scenarios.bullish.confirmation },
              { label: "Next resistance", value: scenarios.bullish.next_resistance || "N/A" },
              { label: "Invalidation", value: scenarios.bullish.invalidation },
            ]}
          />
        </section>
      )}

      {/* 09. Bearish scenario */}
      {scenarios?.bearish && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">09.</span> Bearish scenario</h3>
          <PropertyList
            rows={[
              { label: "Breakdown level", value: scenarios.bearish.breakdown_level || scenarios.bearish.confirmation },
              { label: "Next support", value: scenarios.bearish.next_support || "N/A" },
              { label: "Invalidation", value: scenarios.bearish.invalidation },
            ]}
          />
        </section>
      )}

      {/* 10. Confirmation conditions */}
      {(report.next_confirmation || report.what_would_change) && (
        <section className="rdoc-section">
          <h3 className="rdoc-h"><span className="rdoc-num">10.</span> Confirmation conditions</h3>
          {report.next_confirmation && <p className="rdoc-p"><strong>Next trigger:</strong> {report.next_confirmation}</p>}
          {report.what_would_change && <p className="rdoc-p">{report.what_would_change}</p>}
        </section>
      )}

      {/* 11. Sources and references */}
      <section className="rdoc-section">
        <h3 className="rdoc-h"><span className="rdoc-num">11.</span> Sources and references</h3>
        <ul className="rdoc-list">
          {report.data_sources.map((s, i) => (
            <li key={i} style={{ fontSize: 14 }}>
              {s.url ? (
                <a href={s.url} target="_blank" rel="noreferrer" className="rdoc-link">
                  {s.name} <ExternalLink size={12} aria-hidden="true" style={{ verticalAlign: "middle" }} />
                </a>
              ) : (
                <strong>{s.name}</strong>
              )}
              {s.published && <span className="muted"> ({s.published})</span>}
              {s.detail && <div className="secondary" style={{ fontSize: 13 }}>{s.detail}</div>}
            </li>
          ))}
        </ul>

        <details className="disclosure" style={{ marginTop: 8 }}>
          <summary>Evaluation tracking &amp; immutability metadata</summary>
          <div className="disclosure-body">
            {report.evaluations && report.evaluations.length > 0 && (
              <div className="table-wrapper">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Horizon</th>
                      <th>Expires (XNYS)</th>
                      <th>Status</th>
                      <th className="num">Actual</th>
                      <th className="num">Return</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.evaluations.map((ev) => (
                      <tr key={ev.id}>
                        <td>{ev.horizon_days}D</td>
                        <td className="tabular secondary">{ev.expiration_date}</td>
                        <td className="secondary">{ev.status}</td>
                        <td className="num">{fmtUsd(ev.actual_price)}</td>
                        <td className="num">{fmtPct(ev.return_pct, true)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="az-meta mono">
              ID: {report.research_id} · Strategy: {report.strategy_version} · SHA-256: {report.content_hash.slice(0, 24)}…
            </div>
          </div>
        </details>
      </section>
    </article>
  );
}
