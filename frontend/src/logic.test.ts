import { describe, expect, it } from "vitest";
import { ringDash } from "./components/Ring";
import { roundTo5 } from "./screens/Times";

describe("ring", () => {
  it("fills in proportion and never past full", () => {
    expect(ringDash(0, 1800)).toBe(0);
    expect(ringDash(900, 1800)).toBeCloseTo(Math.PI * 96); // half of 2πr
    expect(ringDash(5000, 1800)).toBeCloseTo(2 * Math.PI * 96);
  });
});

describe("reminder times", () => {
  it("snap to 5-minute steps, like the server requires", () => {
    expect(roundTo5("13:32")).toBe("13:30");
    expect(roundTo5("13:33")).toBe("13:35");
    expect(roundTo5("23:58")).toBe("00:00");
  });
});

import { amount, qtyShort } from "./lib/format";

describe("amounts", () => {
  it("read naturally", () => {
    expect(qtyShort(2)).toBe(" ×2");
    expect(qtyShort(1)).toBe("");
    expect(amount(2, "piece")).toBe("2 pieces");
    expect(amount(0.5, "plate")).toBe("half a plate");
    expect(amount(2, "serving (100 g)")).toBe("2 servings (100 g)");
  });
});
