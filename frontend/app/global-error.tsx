'use client';

import { ErrorFallback } from '@/components/error-fallback';

export default function GlobalError({
    error,
    reset,
}: {
    error: Error & { digest?: string };
    reset: () => void;
}) {
    return (
        <html lang="en">
            <body className="bg-slate-950 text-white">
                <ErrorFallback
                    error={error}
                    reset={reset}
                    title="Critical error"
                    description="The application failed to load. Please refresh the page."
                />
            </body>
        </html>
    );
}
