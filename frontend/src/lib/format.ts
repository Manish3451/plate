// Amounts read like a person would say them: "Egg ×2", "Salad ×½", "2 pieces", "half a plate".

export function qtyShort(qty: number): string {
  if (qty === 1) return "";
  return ` ×${qty === 0.5 ? "½" : qty}`;
}

export function amount(qty: number, unit: string): string {
  if (qty === 0.5) return `half a ${unit}`;
  if (qty === 1) return `1 ${unit}`;
  const [first = unit, ...rest] = unit.split(" "); // "serving (100 g)" → "servings (100 g)"
  return [`${qty} ${first}${first.endsWith("s") ? "" : "s"}`, ...rest].join(" ");
}
