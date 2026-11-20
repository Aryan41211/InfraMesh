interface ServiceCardProps {
  icon: React.ReactNode;
  title: string;
  value: string | number;
  variant?: 'blue' | 'indigo' | 'green' | 'amber' | 'sky' | 'cyan' | 'red';
}

const VARIANT_STYLES: Record<string, string> = {
  blue: 'bg-blue-50 text-blue-600',
  indigo: 'bg-indigo-50 text-indigo-600',
  green: 'bg-green-50 text-green-600',
  amber: 'bg-amber-50 text-amber-600',
  sky: 'bg-sky-50 text-sky-600',
  cyan: 'bg-cyan-50 text-cyan-600',
  red: 'bg-red-50 text-red-600',
};

export function ServiceCard({ icon, title, value, variant = 'blue' }: ServiceCardProps) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg shadow-card p-6 flex items-center gap-3">
      <div className={`p-2.5 rounded-lg flex-shrink-0 ${VARIANT_STYLES[variant]}`}>
        {icon}
      </div>
      <div>
        <p className="text-xs font-medium text-slate-500 uppercase tracking-wider">
          {title}
        </p>
        <p className="text-2xl font-semibold text-slate-900 tabular-nums">
          {value}
        </p>
      </div>
    </div>
  );
}

export default ServiceCard;