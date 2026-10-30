import { motion } from "motion/react";
import type { Mode } from "@/lib/api";

export const MODE_LABELS: Record<Mode, string> = {
  llm_sql: "Standard LLM",
  long_context: "Long-context LLM",
  engine: "CopyThat",
  compare: "Compare",
};
export const SPRING = {
  type: "spring" as const,
  stiffness: 300,
  damping: 30,
  visualDuration: 0.25,
};

export function ModeSwitch({
  mode,
  onChange,
}: {
  mode: Mode;
  onChange: (mode: Mode) => void;
}) {
  return (
    <div className="mode-switch" role="group" aria-label="Answer mode">
      {(["llm_sql", "long_context", "engine", "compare"] as Mode[]).map((value) => (
        <button
          key={value}
          aria-pressed={mode === value}
          onClick={() => onChange(value)}
        >
          {mode === value && (
            <motion.span
              className="mode-thumb"
              layoutId="mode-thumb"
              transition={SPRING}
            />
          )}
          <span>{MODE_LABELS[value]}</span>
        </button>
      ))}
    </div>
  );
}
