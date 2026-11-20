interface DomainServiceCardProps {
  domain: string;
  count: number;
  label: string;
}

const VARIANT_STYLES: Record<string, string> = {
  power: 'bg-amber-50 text-amber-600',
  water: 'bg-sky-50 text-sky-700',
  transport: 'bg-cyan-50 text-cyan-700',
  facility: 'bg-amber-100 text-amber-800',
};

export function DomainServiceCard({ domain, count, label }: DomainServiceCardProps) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl shadow-card p-6 flex items-center gap-3">
      <div className={`p-2.5 rounded-lg flex-shrink-0 ${VARIANT_STYLES[domain] || 'bg-slate-50 text-slate-600'}`}>
        <DomainIcon domain={domain} />
      </div>
      <div>
        <p className="metric-label text-xs font-medium text-slate-500 uppercase tracking-wider">
          {label}
        </p>
        <p className="metric-value text-2xl font-semibold text-slate-900 tabular-nums">
          {count}
        </p>
      </div>
    </div>
  );
}

export default DomainServiceCard;

function DomainIcon({ domain }: { domain: string }) {
  const icons: Record<string, React.ReactNode> = {
    power: <PanelLeft className="w-5 h-5" />,
    water: <Map className="w-5 h-5" />,
    transport: <Settings className="w-5 h-5" />,
    facility: <List className="w-5 h-5" />,
  };
  return icons[domain] || <List className="w-5 h-5" />;
}

import { PanelLeft, Map, Settings, List } from 'lucide-react';