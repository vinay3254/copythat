// API traces may contain provider metadata. Keep all visible text product-neutral.
const names = new Set([
  "Jev",
  "TypeSafe",
  "OpenRouter",
  "Gemini",
  "GPT",
  "OpenAI",
  "Anthropic",
  "Claude",
]);
export function registerModelNames(...models: string[]) {
  for (const model of models) {
    if (!model) continue;
    names.add(model);
    for (const part of model.split("/"))
      if (part.length > 2 && part !== "auto") names.add(part);
  }
}
export function displayText(value: string) {
  let text = value;
  for (const name of [...names].sort((a, b) => b.length - a.length)) {
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    text = text.replace(new RegExp(`\\b${escaped}[\\w.-]*`, "gi"), "service");
  }
  return text;
}

export function displayPayload(value: unknown): unknown {
  if (typeof value === "string") return displayText(value);
  if (Array.isArray(value)) return value.map(displayPayload);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value).map(([key, item]) => [
        displayText(key),
        /model|provider|vendor/i.test(key)
          ? "Service metadata"
          : displayPayload(item),
      ]),
    );
  }
  return value;
}

export function formatCost(value: number) {
  if (value > 0 && value < 0.00001) return '<$0.00001';
  return '$' + value.toLocaleString('en-US', { maximumFractionDigits: 5 });
}
