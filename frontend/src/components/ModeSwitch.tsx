import { motion } from "motion/react";
import type { Mode } from "@/lib/api";

export const MODE_LABELS: Record<Mode, string> = {
  llm_sql: "Standard LLM",
  long_context: "Long-context LLM",
  engine: "CopyThat",
  compare: "Compare",
};
export const SHORT_MODE_LABELS: Record<Mode, string> = {
  llm_sql: "SQL",
  long_context: "1M+",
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
      {(["long_context", "engine", "compare"] as Mode[]).map((value) => {
        const isSelected = mode === value;
        return (
          <button
            key={value}
            aria-label={MODE_LABELS[value]}
            aria-pressed={isSelected}
            onClick={() => onChange(value)}
            style={{
              position: "relative",
              color: isSelected ? "var(--primary-foreground)" : "var(--foreground)",
            }}
          >
            {isSelected && (
              <motion.span
                className="mode-thumb"
                layoutId="mode-thumb"
                transition={SPRING}
                style={{
                  position: "absolute",
                  inset: 0,
                  backgroundColor: "var(--primary)",
                  borderRadius: "7px",
                  zIndex: 1,
                  pointerEvents: "none",
                }}
              />
            )}
            <span
              className="hidden sm:inline"
              style={{ position: "relative", zIndex: 2 }}
            >
              {MODE_LABELS[value]}
            </span>
            <span
              className="inline sm:hidden"
              style={{ position: "relative", zIndex: 2 }}
            >
              {SHORT_MODE_LABELS[value]}
            </span>
          </button>
        );
      })}
    </div>
  );
}
