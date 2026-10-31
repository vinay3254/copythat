import { cn } from '@/lib/utils';

export function BrandLogo({ className = '', decorative = false }: { className?: string; decorative?: boolean }) {
  return <span className={cn('brand-logo', className)}>
    <img src="/brand-logo.jpeg" alt={decorative ? '' : 'CopyThat'} />
  </span>;
}
