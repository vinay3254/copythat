import { useEffect, useState } from "react";
import { useReducedMotion } from "motion/react";
import type { AskResponse, CompareResponse, Usage } from "@/lib/api";

function Count({ value, digits = 0 }: { value: number; digits?: number }) {
  const reduce = useReducedMotion();
  const [current, setCurrent] = useState(reduce ? value : 0);
  useEffect(() => {
    if (reduce) {
      setCurrent(value);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 250);
      setCurrent(value * (1 - Math.pow(1 - t, 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value, reduce]);
  return <>{current.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}</>;
}

export function UsageSplit({ usage }: { usage: Usage }) {
  return (
    <div className="usage-split">
      <table>
        <caption className="sr-only">Token and cost breakdown</caption>
        <thead><tr><th scope="col">Stage</th><th scope="col">Input</th><th scope="col">Output</th><th scope="col">Cost</th></tr></thead>
        <tbody>
          {(["decision", "answer"] as const).map((stage) => (
            <tr key={stage}>
              <th scope="row">{stage === "decision" ? "Decisions" : "Answer"}</th>
              <td>{usage[stage].tokens_in.toLocaleString("en-US")}</td>
              <td>{usage[stage].tokens_out.toLocaleString("en-US")}</td>
              <td>${usage[stage].cost_usd.toFixed(8)}{stage === "answer" && usage.answer.estimated ? " (estimated)" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>{usage.total_tokens.toLocaleString("en-US")} tokens · ${usage.total_cost_usd.toFixed(8)} total</p>
    </div>
  );
}

export function UsageComparison({ data }: { data: CompareResponse }) {
  const a = data.engine.result.usage;
  const b = data.llm_sql.result.usage;
  function ratio(x: number, y: number, unit: string) {
    if (x === y) return `Both have the same ${unit}`;
    const name = x < y ? "Context Engine" : "Standard LLM";
    const low = Math.min(x, y), high = Math.max(x, y);
    if (low === 0) return `${name} has zero recorded cost`;
    return `${name} is ${(high / low).toFixed(1)} times cheaper`;
  }
  const cost = ratio(a.total_cost_usd, b.total_cost_usd, "cost");
  const tokens = a.total_tokens === b.total_tokens ? "same token count" :
    Math.min(a.total_tokens, b.total_tokens) === 0 ?
      `${a.total_tokens > b.total_tokens ? "Context Engine" : "Standard LLM"} uses ${Math.max(a.total_tokens, b.total_tokens).toLocaleString("en-US")} more tokens` :
      `${a.total_tokens > b.total_tokens ? "Context Engine" : "Standard LLM"} uses ${(Math.max(a.total_tokens, b.total_tokens) / Math.min(a.total_tokens, b.total_tokens)).toFixed(1)} times more tokens`;
  return <p className="usage-comparison">{cost} · {tokens}{a.answer.estimated || b.answer.estimated ? " · cost includes estimates" : ""}</p>;
}

export function AnswerMetrics({ data }: { data: AskResponse }) {
  const r = data.result;
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="answer-metrics">
      <span><Count value={r.latency_s} digits={1} />s</span>
      <span><Count value={r.calls_used} />/{r.budget} {data.mode === "llm_sql" ? "queries" : "retrievals"}</span>
      <span><Count value={data.rows_read} /> rows read</span>
      <div className="usage-details">
        <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)} aria-label="Token and cost usage; expand for breakdown">
          <Count value={r.usage.total_tokens} /> tokens · $<Count value={r.usage.total_cost_usd} digits={5} />
        </button>
        <div className="usage-popover" data-expanded={expanded}><UsageSplit usage={r.usage} /></div>
      </div>
      <span><Count value={r.citations.length} /> citations</span>
    </div>
  );
}
