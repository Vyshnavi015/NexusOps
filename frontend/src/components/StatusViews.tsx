import { AlertTriangle, Loader2 } from 'lucide-react';

export function LoadingState({ label = 'Loading data from backend...' }: { label?: string }) {
  return (
    <div className="state-box row-gap" role="status">
      <Loader2 size={16} />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="state-box state-error row-gap" role="alert" style={{ justifyContent: 'space-between' }}>
      <span className="row-gap">
        <AlertTriangle size={16} />
        <span>{message}</span>
      </span>
      {onRetry && (
        <button className="btn" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return <div className="state-box">{message}</div>;
}
