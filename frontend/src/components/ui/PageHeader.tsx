import { Button } from './Button';
import { RefreshCw } from 'lucide-react';

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  onRefresh?: () => void;
}

export function PageHeader({
  title,
  subtitle,
  actions,
  onRefresh,
}: PageHeaderProps) {
  return (
    <div className="page-header">
      <div className="page-header-content">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      <div className="page-actions">
        {onRefresh && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onRefresh}
            aria-label="Refresh dashboard"
          >
            <RefreshCw className="w-4 h-4" /> Refresh
          </Button>
        )}
        {actions}
      </div>
    </div>
  );
}

export default PageHeader;