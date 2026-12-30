interface Props {
  variant?: "analyze" | "chart" | "table" | "document";
}

export function SkeletonLoader({ variant = "table" }: Props) {
  if (variant === "chart") {
    return (
      <div className="skel-group" style={{ padding: 14, gap: 12 }} aria-busy="true" aria-label="Loading chart">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
          <div className="skel-line" style={{ width: 220, height: 24 }} />
          <div className="skel-line" style={{ width: 180, height: 24 }} />
          <div className="skel-line" style={{ width: 88, height: 24 }} />
        </div>
        <div className="skel-block" style={{ height: 460 }} />
      </div>
    );
  }
  if (variant === "analyze") {
    return (
      <div className="skel-group" aria-busy="true" aria-label="Loading analysis">
        <div className="skel-line" style={{ width: "28%", height: 28 }} />
        <div className="skel-line" style={{ width: "42%", height: 14 }} />
        <div style={{ display: "grid", gridTemplateColumns: "3fr 2fr", gap: 36, marginTop: 12 }}>
          <div className="skel-block" />
          <div className="skel-block" />
        </div>
        <div className="skel-block" style={{ height: 360, marginTop: 12 }} />
      </div>
    );
  }
  if (variant === "document") {
    return (
      <div className="skel-group" style={{ maxWidth: 740 }} aria-busy="true" aria-label="Loading document">
        <div className="skel-line" style={{ width: "40%", height: 26 }} />
        <div className="skel-line" style={{ width: "65%" }} />
        <div className="skel-line" style={{ width: "95%", marginTop: 10 }} />
        <div className="skel-line" style={{ width: "92%" }} />
        <div className="skel-line" style={{ width: "78%" }} />
      </div>
    );
  }
  return (
    <div className="skel-group" aria-busy="true" aria-label="Loading data">
      <div className="skel-line" style={{ width: "100%", height: 32 }} />
      <div className="skel-line" style={{ width: "100%", height: 36 }} />
      <div className="skel-line" style={{ width: "100%", height: 36 }} />
      <div className="skel-line" style={{ width: "92%", height: 36 }} />
    </div>
  );
}
