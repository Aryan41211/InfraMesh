interface LoadingSkeletonProps {
  width?: string | number;
  height?: string | number;
}

export function LoadingSkeleton({ width = '100%', height = '16px' }: LoadingSkeletonProps) {
  return (
    <div
      className="animate-pulse bg-slate-200 rounded-lg"
      style={{ width, height }}
    />
  );
}

export default LoadingSkeleton;