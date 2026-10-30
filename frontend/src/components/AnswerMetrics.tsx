import { useEffect, useState } from "react";
import { useReducedMotion } from "motion/react";
import type { AskResponse } from "@/lib/api";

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
  return <>{current.toFixed(digits)}</>;
}

export function AnswerMetrics({ data }: { data: AskResponse }) {
  const r = data.result;
  return (
    <div className="answer-metrics">
      <span>
        <Count value={r.latency_s} digits={1} />s
      </span>
      <span>
        <Count value={r.calls_used} />/{r.budget}{" "}
        {data.mode === "llm_sql" ? "queries" : "retrievals"}
      </span>
      <span>
        <Count value={data.rows_read} /> rows read
      </span>
      <span>
        $<Count value={r.cost_usd} digits={5} />
      </span>
      <span>
        <Count value={r.citations.length} /> citations
      </span>
    </div>
  );
}
