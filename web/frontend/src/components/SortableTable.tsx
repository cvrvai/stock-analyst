import React, { useMemo, useState } from "react";

export interface ColumnDef<T> {
  key: string;
  label: string;
  align?: "left" | "right";
  type?: "text" | "number";
  sortable?: boolean;
  sortValue?: (row: T) => string | number | null | undefined;
  render: (row: T) => React.ReactNode;
}

interface Props<T> {
  id: string;
  caption: string;
  rows: T[];
  columns: ColumnDef<T>[];
  rowKey: (row: T, idx: number) => string;
  defaultSortKey?: string;
  defaultSortDir?: "ascending" | "descending";
  emptyText?: string;
}

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

export function SortableTable<T>({
  id,
  caption,
  rows,
  columns,
  rowKey,
  defaultSortKey,
  defaultSortDir = "descending",
  emptyText = "No matching records.",
}: Props<T>) {
  const [sortKey, setSortKey] = useState<string | null>(defaultSortKey || null);
  const [sortDir, setSortDir] = useState<"ascending" | "descending">(defaultSortDir);
  const [statusMsg, setStatusMsg] = useState("");

  const sortedRows = useMemo(() => {
    if (!sortKey) return rows;
    const col = columns.find((c) => c.key === sortKey);
    if (!col) return rows;
    const factor = sortDir === "ascending" ? 1 : -1;
    const getter = col.sortValue ?? ((r: T) => (r as any)[col.key]);
    return [...rows].sort((a, b) => {
      const av = getter(a);
      const bv = getter(b);
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (col.type === "number") {
        return factor * (Number(av) - Number(bv));
      }
      return factor * collator.compare(String(av), String(bv));
    });
  }, [rows, columns, sortKey, sortDir]);

  function onSort(col: ColumnDef<T>) {
    const nextDir: "ascending" | "descending" =
      sortKey === col.key ? (sortDir === "ascending" ? "descending" : "ascending") : "ascending";
    setSortKey(col.key);
    setSortDir(nextDir);
    setStatusMsg(`Sorted by ${col.label}, ${nextDir}, ${rows.length} rows`);
  }

  return (
    <>
      <div role="status" aria-live="polite" className="sr-only">
        {statusMsg}
      </div>
      <div tabIndex={0} role="region" aria-labelledby={`${id}-caption`} className="table-wrapper">
        <table className="data-table">
          <caption id={`${id}-caption`}>{caption}</caption>
          <thead>
            <tr>
              {columns.map((col) => {
                const isSorted = sortKey === col.key;
                const isSortable = col.sortable !== false;
                return (
                  <th
                    key={col.key}
                    scope="col"
                    className={col.align === "right" ? "num" : undefined}
                    aria-sort={isSorted ? sortDir : undefined}
                  >
                    {isSortable ? (
                      <button
                        type="button"
                        aria-description="Sortable"
                        onClick={() => onSort(col)}
                      >
                        <span>{col.label}</span>
                        <span className="sort-indicator" aria-hidden="true" />
                      </button>
                    ) : (
                      col.label
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {sortedRows.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="empty-state">
                  {emptyText}
                </td>
              </tr>
            ) : (
              sortedRows.map((row, idx) => (
                <tr key={rowKey(row, idx)}>
                  {columns.map((col) => (
                    <td key={col.key} className={col.align === "right" ? "num" : undefined}>
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
