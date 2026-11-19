interface StatusBadgeProps {
  status: string;
}

const STATUS_STYLES: Record<string, string> = {
  active: 'bg-green-50 text-green-700 border-green-200',
  inactive: 'bg-slate-50 text-slate-700 border-slate-200',
  out_of_service: 'bg-amber-50 text-amber-700 border-amber-200',
  completed: 'bg-green-50 text-green-700 border-green-200',
  failed: 'bg-red-50 text-red-700 border-red-200',
  running: 'bg-blue-50 text-blue-700 border-blue-200',
  pending: 'bg-slate-50 text-slate-700 border-slate-200',
};

export function StatusBadge({ status }: StatusBadgeProps) {
  return (
    <span
      className={`status-badge px-2 py-1 rounded text-xs font-medium border ${STATUS_STYLES[status] || 'bg-slate-50 text-slate-700 border-slate-200'}`}
    >
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
}

export default StatusBadge;