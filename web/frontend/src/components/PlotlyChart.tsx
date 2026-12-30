import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface Props {
  data: any[];
  layout: Record<string, any>;
  config?: Record<string, any>;
  height?: number;
  ariaLabel?: string;
}

export function PlotlyChart({ data, layout, config, height = 520, ariaLabel }: Props) {
  const elRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = elRef.current;
    if (!el) return;
    Plotly.react(
      el,
      data,
      { ...layout, autosize: true },
      {
        responsive: true,
        displaylogo: false,
        modeBarButtonsToRemove: ["lasso2d", "select2d"],
        ...config,
      }
    );

    const ro = new ResizeObserver(() => {
      if (elRef.current) {
        Plotly.Plots.resize(elRef.current);
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
    };
  }, [data, layout, config]);

  useEffect(() => {
    return () => {
      if (elRef.current) {
        Plotly.purge(elRef.current);
      }
    };
  }, []);

  return (
    <div
      ref={elRef}
      style={{ width: "100%", height: `${height}px`, minWidth: 0 }}
      role="img"
      aria-label={ariaLabel || "Interactive financial chart"}
    />
  );
}
