import { useRef, type ReactNode } from "react";
import type { ResearchViewMode } from "../../types";

interface Props {
  mode: ResearchViewMode;
  chartHeight: number;
  onResizeChart: (nextHeight: number) => void;
  chart: ReactNode;
  analysis: ReactNode;
}

export function ResearchLayout({
  mode,
  chartHeight,
  onResizeChart,
  chart,
  analysis,
}: Props) {
  const dragStartRef = useRef<{ y: number; h: number } | null>(null);

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragStartRef.current = { y: e.clientY, h: chartHeight };
  };

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragStartRef.current) return;
    const delta = e.clientY - dragStartRef.current.y;
    const next = Math.max(260, Math.min(680, dragStartRef.current.h + delta));
    onResizeChart(next);
  };

  const onPointerUp = () => {
    dragStartRef.current = null;
  };

  return (
    <div className={`cf-layout is-${mode}`}>
      <div className={mode === "research" ? "cf-chart-sticky" : "cf-chart-block"}>
        {chart}
        {mode === "research" && (
          <div
            className="cf-splitter"
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize chart height"
            aria-valuenow={chartHeight}
            aria-valuemin={260}
            aria-valuemax={680}
            tabIndex={0}
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onKeyDown={(e) => {
              if (e.key === "ArrowUp") {
                e.preventDefault();
                onResizeChart(Math.max(260, chartHeight - 24));
              } else if (e.key === "ArrowDown") {
                e.preventDefault();
                onResizeChart(Math.min(680, chartHeight + 24));
              }
            }}
          >
            <span className="cf-splitter-handle" aria-hidden="true" />
          </div>
        )}
      </div>
      <div className="cf-below">{analysis}</div>
    </div>
  );
}
