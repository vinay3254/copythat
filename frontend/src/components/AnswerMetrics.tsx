import { formatCost } from "@/lib/display";
import { useEffect, useRef, useState } from "react";
import { useReducedMotion } from "motion/react";
import type { AskResponse, CompareResponse, Usage } from "@/lib/api";

export function Count({ value, digits = 0 }: { value: number; digits?: number }) {
  const reduce = useReducedMotion();
  const [current, setCurrent] = useState(reduce ? value : 0);
  const previous = useRef(current);
  useEffect(() => {
    if (reduce) {
      previous.current = value;
      setCurrent(value);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const from = previous.current;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 250);
      previous.current = from + (value - from) * (1 - Math.pow(1 - t, 3));
      setCurrent(previous.current);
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
              <td>{formatCost(usage[stage].cost_usd)}{usage[stage].estimated ? " (estimated)" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>{usage.total_tokens.toLocaleString("en-US")} tokens · {formatCost(usage.total_cost_usd)} total</p>
    </div>
  );
}

export function UsageComparison({ data }: { data: CompareResponse }) {
  const a = data.engine.result.usage;
  function comparison(x: number, y: number, unit: string, other: string) {
    if (x === y) return `CopyThat and ${other} used the same ${unit}`;
    const name = x < y ? "CopyThat" : other;
    const low = Math.min(x, y), high = Math.max(x, y);
    if (low === 0) return `${name} recorded zero ${unit}`;
    return unit === 'tokens' ? `${name} used ${(high / low).toFixed(1)}× fewer tokens` :
      `${name} cost ${(high / low).toFixed(1)}× less`;
  }
  const others = [data.llm_sql, data.long_context].filter((r): r is NonNullable<typeof r> => Boolean(r));
  return <div className="usage-comparison">{others.map(response => {
    const b = response.result.usage;
    const name = response.mode === 'long_context' ? 'Long-context LLM' : 'Standard LLM';
    return <p key={name}>{comparison(a.total_tokens, b.total_tokens, 'tokens', name)} · {comparison(a.total_cost_usd, b.total_cost_usd, 'cost', name)}{a.answer.estimated || b.answer.estimated || a.decision.estimated || b.decision.estimated ? " · cost includes estimates" : ""}</p>;
  })}</div>;
}

export function AnswerMetrics({ data }: { data: AskResponse }) {
  const r = data.result;
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="answer-metrics" data-total-tokens={r.usage.total_tokens} data-total-cost={r.usage.total_cost_usd}>
      <span><Count value={r.latency_s} digits={1} />s</span>
      <span><Count value={r.calls_used} />/{r.budget} {data.mode === "llm_sql" ? "queries" : "retrievals"}</span>
      <span><Count value={data.rows_read} /> rows read</span>
      <div className="usage-details">
        <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)} aria-label="Token and cost usage; expand for breakdown">
          <Count value={r.usage.total_tokens} /> tokens · {formatCost(r.usage.total_cost_usd)}
        </button>
        <div className="usage-popover" data-expanded={expanded}><UsageSplit usage={r.usage} /></div>
      </div>
      <span><Count value={r.citations.length} /> citations</span>
    </div>
  );
}
