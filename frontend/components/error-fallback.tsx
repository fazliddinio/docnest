'use client';

import { useEffect } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { reportClientError } from '@/lib/observability';

interface ErrorFallbackProps {
    error: Error & { digest?: string };
    reset: () => void;
    title?: string;
    description?: string;
}

export function ErrorFallback({
    error,
    reset,
    title = 'Something went wrong',
    description = 'An unexpected error occurred. You can try again or return to the dashboard.',
}: ErrorFallbackProps) {
    useEffect(() => {
        reportClientError(error, { surface: 'error-boundary' });
    }, [error]);

    return (
        <div className="flex min-h-[50vh] flex-col items-center justify-center px-4 text-center">
            <div className="mb-6 flex h-16 w-16 items-center justify-center rounded-full bg-red-500/10 border border-red-500/20">
                <AlertTriangle className="h-8 w-8 text-red-400" aria-hidden="true" />
            </div>
            <h1 className="text-2xl font-bold text-white">{title}</h1>
            <p className="mt-2 max-w-md text-slate-400">{description}</p>
            {process.env.NODE_ENV === 'development' && (
                <pre className="mt-4 max-w-xl overflow-auto rounded-lg bg-slate-900 p-4 text-left text-xs text-red-300">
                    {error.message}
                </pre>
            )}
            <Button onClick={reset} className="mt-6 bg-blue-600 hover:bg-blue-700">
                <RefreshCw className="mr-2 h-4 w-4" aria-hidden="true" />
                Try again
            </Button>
        </div>
    );
}
