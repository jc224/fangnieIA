import type { ReactNode } from "react";

export type Column<T> = {
  label: string;
  numeric?: boolean;
  render: (row: T) => ReactNode;
};

type Props<T> = {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  selectedKey?: string;
  onSelect?: (row: T) => void;
};

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  selectedKey,
  onSelect,
}: Props<T>) {
  return (
    <div className="scroll">
      <table className="stack">
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.label}
                className={column.numeric ? "num" : undefined}
              >
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              className={rowKey(row) === selectedKey ? "sel" : undefined}
              tabIndex={onSelect && 0}
              onClick={onSelect && (() => onSelect(row))}
              onKeyDown={
                onSelect &&
                ((event) => {
                  if (event.key === "Enter") onSelect(row);
                })
              }
            >
              {columns.map((column) => (
                <td
                  key={column.label}
                  className={column.numeric ? "num" : undefined}
                  data-l={column.label}
                >
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
