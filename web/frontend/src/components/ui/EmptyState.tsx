import type { ReactNode } from "react";

interface Props {
  title: string;
  description?: string;
  codeHint?: string;
  action?: ReactNode;
}

export function EmptyState({ title, description, codeHint, action }: Props) {
  return (
    <div className="empty-state" role="status">
      <h3 className="empty-state-title">{title}</h3>
      {description && <p className="empty-state-desc">{description}</p>}
      {codeHint && <code className="empty-state-code mono">{codeHint}</code>}
      {action && <div style={{ marginTop: 8 }}>{action}</div>}
    </div>
  );
}
