import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import type { Meta } from "@/lib/api";
import { displayText } from "@/lib/display";

type MetaSource = Meta["sources"][number];

const GROUPS: { title: string; test: (s: MetaSource) => boolean }[] = [
  { title: "Dataset", test: s => !s.record_types?.includes("mcp") && s.name !== "uploads" && s.name !== "memory" },
  { title: "Your files", test: s => s.name === "uploads" },
  { title: "Connected (MCP)", test: s => Boolean(s.record_types?.includes("mcp")) },
];

/** "Answer from": which sources CopyThat and the long-context LLM may use in this chat. null = all. */
export function SourcePicker({ sources, value, onChange, disabled }: {
  sources: MetaSource[];
  value: string[] | null;
  onChange: (value: string[] | null) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const picked = value?.filter(name => sources.some(s => s.name === name)) ?? null;
  const all = !picked || picked.length === 0;
  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  function toggle(name: string) {
    const current = all ? sources.map(s => s.name) : picked!;
    const next = current.includes(name) ? current.filter(n => n !== name) : [...current, name];
    onChange(next.length === 0 || next.length === sources.length ? null : next);
  }
  const label = all ? "All sources" : picked!.length <= 2 ? picked!.map(displayText).join(", ") : `${picked!.length} sources`;

  return (
    <div className="source-picker" ref={box}>
      <button type="button" className="source-picker-button" aria-haspopup="true" aria-expanded={open}
        disabled={disabled || sources.length === 0} onClick={() => setOpen(o => !o)}>
        <span className="source-picker-label">Answer from</span>
        <b>{label}</b>
        <ChevronDown size={14} aria-hidden="true" />
      </button>
      {open && (
        <div className="source-picker-panel" role="group" aria-label="Sources for this chat">
          <button type="button" className="source-picker-all" aria-pressed={all} onClick={() => onChange(null)}>
            All sources {all && <Check size={14} aria-hidden="true" />}
          </button>
          {GROUPS.map(group => {
            const items = sources.filter(group.test);
            if (!items.length) return null;
            return (
              <fieldset key={group.title}>
                <legend>{group.title}</legend>
                {items.map(s => {
                  const checked = all || picked!.includes(s.name);
                  return (
                    <div key={s.name} className="source-picker-row">
                      <label>
                        <input type="checkbox" checked={checked} onChange={() => toggle(s.name)} />
                        <span>{displayText(s.name)}</span>
                        <small>{displayText(s.description)}</small>
                      </label>
                      <button type="button" className="source-picker-only" onClick={() => onChange([s.name])}
                        aria-label={`Answer only from ${s.name}`}>Only</button>
                    </div>
                  );
                })}
              </fieldset>
            );
          })}
          <p>Applies to this chat. The long-context LLM reads only these sources, so picking fewer lets it fit.</p>
        </div>
      )}
    </div>
  );
}
