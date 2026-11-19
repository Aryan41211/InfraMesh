interface SectionHeaderProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}

export function SectionHeader({ title, subtitle, action }: SectionHeaderProps) {
  return (
    <div className="section-header flex items-center justify-between mb-4">
      <div>
        <h2 className="section-title text-lg font-semibold text-slate-900">
          {title}
        </h2>
        {subtitle && <p className="section-subtitle text-sm text-slate-500">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export default SectionHeader;