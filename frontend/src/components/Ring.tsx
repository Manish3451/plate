// The signature detail: a thin "plate" ring that fills as you eat.
// SVG circles draw a dash of length `eaten`, then a gap; turned -90° so it starts at 12 o'clock.

const R = 96;
const CIRC = 2 * Math.PI * R; // ≈ 603

export function ringDash(eaten: number, target: number): number {
  if (target <= 0) return 0;
  return Math.min(1, Math.max(0, eaten / target)) * CIRC;
}

export function Ring({ eaten, target, left }: { eaten: number; target: number; left: number }) {
  const over = left < 0;
  return (
    <div className="relative mx-auto h-[210px] w-[210px]">
      <svg width="210" height="210" viewBox="0 0 210 210" role="img" aria-label={`${eaten} of ${target} kcal eaten`}>
        <circle cx="105" cy="105" r={R} fill="#fff" stroke="#e7e5dd" strokeWidth="6" />
        <circle cx="105" cy="105" r="80" fill="none" stroke="#efede6" strokeWidth="1" />
        {eaten > 0 && (
        <circle
          className="ring-progress"
          cx="105"
          cy="105"
          r={R}
          fill="none"
          stroke={over ? "#8a4b2a" : "#2f5d50"}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray={`${ringDash(eaten, target)} ${CIRC}`}
          transform="rotate(-90 105 105)"
        />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-0.5">
        <span className="text-[44px] font-semibold tracking-tight">{Math.abs(left).toLocaleString("en-IN")}</span>
        <span className="text-[13px] text-muted">
          {over ? "kcal over" : "kcal left"} of {target.toLocaleString("en-IN")}
        </span>
      </div>
    </div>
  );
}
