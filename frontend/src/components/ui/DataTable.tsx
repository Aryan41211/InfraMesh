import React from 'react';

interface DataTableProps<T> {
  columns: { key: string; label: string }[];
  data: T[];
  emptyMessage?: string;
  emptyIcon?: React.ComponentType<{ className?: string }>;
  rowRenderer?: (item: T, index: number) => React.ReactNode;
  className?: string;
}

export function DataTable<T>({
  columns,
  data,
  emptyMessage = 'No data available',
  emptyIcon,
  rowRenderer,
  className,
}: DataTableProps<T>) {
  return (
    <div className={`table-wrapper ${className || ''}`}>
      <table className="data-table w-full text-left border-collapse">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} className="data-table th">
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-4 py-8 text-center text-slate-500">
                {emptyIcon && (
                  <React.createElement(emptyIcon, { className: 'w-6 h-6 mx-auto mb-2 text-slate-400' }) />
                )}
                <p className="text-sm">{emptyMessage}</p>
              </td>
            </tr>
          ) : (
            data.map((item, index) => (
              <tr
                key={String(index)}
                className="border-b border-slate-100 hover:bg-slate-50 transition-colors"
              >
                {rowRenderer ? (
                  rowRenderer(item, index)
                ) : (
                  columns.map((col) => (
                    <td key={col.key} className="data-table td">
                      {String((item as any)[col.key])}
                    </td>
                  ))
                )}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

export default DataTable;
