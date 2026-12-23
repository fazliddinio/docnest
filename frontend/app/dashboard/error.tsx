'use client';

import Link from 'next/link';
import { ErrorFallback } from '@/components/error-fallback';
import { Button } from '@/components/ui/button';

export default function DashboardError({
    error,
    reset,
}: {
    error: Error & { digest?: string };
    reset: () => void;
}) {
    return (
        <div className="space-y-4">
            <ErrorFallback
                error={error}
                reset={reset}
                title="Dashboard error"
                description="This page failed to load. Your session is still active."
            />
            <div className="flex justify-center">
                <Button asChild variant="outline" className="border-slate-700 text-slate-300">
                    <Link href="/dashboard">Back to dashboard</Link>
                </Button>
            </div>
        </div>
    );
}
