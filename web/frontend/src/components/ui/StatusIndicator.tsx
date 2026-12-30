interface Props {
  tone: "positive" | "negative" | "warning" | "neutral";
  label: string;
  subtle?: boolean;
}

export function StatusIndicator({ tone, label, subtle = false }: Props) {
  if (subtle) {
    return (
      <span className={`badge badge-${tone}`}>
        {label}
      </span>
    );
  }
  return (
    <span className={`status-ind is-${tone}`}>
      <span className="status-dot" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
