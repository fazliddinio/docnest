'use client';

const TRACE_KEY = 'docnest_trace_id';

export function getOrCreateTraceId(): string {
    if (typeof window === 'undefined') {
        return crypto.randomUUID();
    }
    const existing = sessionStorage.getItem(TRACE_KEY);
    if (existing) {
        return existing;
    }
    const traceId = crypto.randomUUID();
    sessionStorage.setItem(TRACE_KEY, traceId);
    return traceId;
}

export function captureTraceIdFromResponse(response: Response): void {
    const traceId =
        response.headers.get('x-trace-id') ||
        response.headers.get('X-Trace-ID');
    if (traceId && typeof window !== 'undefined') {
        sessionStorage.setItem(TRACE_KEY, traceId);
    }
}

export function getActiveTraceId(): string | null {
    if (typeof window === 'undefined') {
        return null;
    }
    return sessionStorage.getItem(TRACE_KEY);
}

interface ErrorContext {
    surface?: string;
    [key: string]: unknown;
}

export function reportClientError(error: unknown, context?: ErrorContext): void {
    const traceId = getActiveTraceId();
    const message = error instanceof Error ? error.message : String(error);
    const payload = {
        message,
        traceId,
        context,
        url: typeof window !== 'undefined' ? window.location.href : undefined,
        timestamp: new Date().toISOString(),
    };

    if (process.env.NODE_ENV === 'development') {
        console.error('[client-error]', payload, error);
    }
}
