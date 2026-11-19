interface DomainBadgeProps {
  domain: string;
}

const DOMAIN_STYLES: Record<string, string> = {
  power: 'bg-amber-50 text-amber-700 border-amber-200',
  water: 'bg-sky-50 text-sky-700 border-sky-200',
  transport: 'bg-cyan-50 text-cyan-700 border-cyan-200',
  facility: 'bg-amber-100 text-amber-800 border-amber-200',
};

export function DomainBadge({ domain }: DomainBadgeProps) {
  return (
    <span
      className={`badge inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${DOMAIN_STYLES[domain] || 'bg-slate-50 text-slate-700 border-slate-200'}`}
    >
      {domain.charAt(0).toUpperCase() + domain.slice(1)}
    </span>
  );
}

export default DomainBadge;