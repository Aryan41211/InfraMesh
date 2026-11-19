import { Card } from './Card';
import { CardHeader } from './Card';
import { CardContent } from './Card';
import { CardTitle } from './Card';
import { CardDescription } from './Card';

interface MetricCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: React.ReactNode;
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

export function MetricCard({
  title,
  value,
  subtitle,
  icon,
  variant = 'blue',
}: MetricCardProps) {
  return (
    <Card className="metric-card p-5 flex items-center gap-3">
      <div className={`metric-icon p-2.5 rounded-lg flex-shrink-0 ${VARIANT_STYLES[variant]}`}>
        {icon}
      </div>
      <CardHeader className="flex flex-col space-y-0.5">
        <CardTitle className="metric-label text-xs font-medium text-slate-500 uppercase tracking-wider">
          {title}
        </CardTitle>
        <CardTitle className="metric-value text-2xl font-semibold text-slate-900 tabular-nums">
          {value}
        </CardTitle>
      </CardHeader>
      {subtitle && (
        <CardContent className="text-xs text-slate-500">{subtitle}</CardContent>
      )}
    </Card>
  );
}

export default MetricCard;