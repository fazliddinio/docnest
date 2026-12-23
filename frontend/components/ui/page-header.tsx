import * as React from 'react';
import { cn } from '@/lib/utils';

interface PageHeaderProps {
    title: React.ReactNode;
    description?: React.ReactNode;
    icon?: React.ReactNode;
    actions?: React.ReactNode;
    className?: string;
}

/** Standardized page chrome for dashboard surfaces. */
export function PageHeader({ title, description, icon, actions, className }: PageHeaderProps) {
    return (
        <header
            className={cn(
                'mb-6 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between',
                className,
            )}
        >
            <div className="min-w-0 flex-1">
                <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                    {icon && <span className="text-blue-400">{icon}</span>}
                    <span className="truncate">{title}</span>
                </h1>
                {description && (
                    <p className="mt-1 text-sm text-slate-300 sm:text-base">{description}</p>
                )}
            </div>
            {actions && <div className="flex flex-shrink-0 flex-wrap items-center gap-2">{actions}</div>}
        </header>
    );
}
