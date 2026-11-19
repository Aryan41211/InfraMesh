import { AlertTriangle, RefreshCw } from 'lucide-react';
import { Button } from './Button';

interface ErrorStateProps {
  title: string;
  description?: string;
  onRetry?: () => void;
  retryLabel?: string;
}

export function ErrorState({
  title,
  description,
  onRetry,
  retryLabel = 'Retry',
}: ErrorStateProps) {
  return (
    <div className="alert alert-error">
      <AlertTriangle aria-hidden="true" className="alert-icon text-red-600" />
      <div className="alert-content">
        <p className="alert-title text-sm font-medium text-slate-900 mb-0.5">
          {title}
        </p>
        {description && (
          <p className="alert-desc text-xs text-slate-500">{description}</p>
        )}
        {onRetry && (
          <button
            onClick={onRetry}
            className="btn btn-primary btn-sm mt-3"
          >
            <RefreshCw className="w-4 h-4" /> {retryLabel}
          </button>
        )}
      </div>
    </div>
  );
}

export default ErrorState;