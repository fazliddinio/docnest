/**
 * Typed API client wrapper.
 *
 * Generate fresh types from the backend OpenAPI schema:
 *   npm run generate:api
 */
import createClient from 'openapi-fetch';
import type { paths } from '@/lib/api/schema';
import { getOrCreateTraceId } from '@/lib/observability';

const CSRF_COOKIE = 'docnest_csrf';

function getCsrfToken(): string | null {
    if (typeof document === 'undefined') {
        return null;
    }
    const match = document.cookie.match(new RegExp(`(?:^|; )${CSRF_COOKIE}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : null;
}

export const typedApi = createClient<paths>({
    baseUrl: '/api/proxy',
    credentials: 'include',
    headers: {
        'Content-Type': 'application/json',
    },
});

typedApi.use({
    onRequest({ request }) {
        request.headers.set('X-Trace-ID', getOrCreateTraceId());
        const method = request.method.toUpperCase();
        if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
            const csrf = getCsrfToken();
            if (csrf) {
                request.headers.set('X-CSRF-Token', csrf);
            }
        }
        return request;
    },
});

export type { paths };
