import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';
import { captureTraceIdFromResponse, getOrCreateTraceId } from '@/lib/observability';

export const CSRF_COOKIE = 'docnest_csrf';

function getCsrfToken(): string | null {
    if (typeof document === 'undefined') {
        return null;
    }
    const match = document.cookie.match(new RegExp(`(?:^|; )${CSRF_COOKIE}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : null;
}

export const apiClient = axios.create({
    baseURL: '/api/proxy',
    withCredentials: true,
});

apiClient.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
        config.headers['X-Trace-ID'] = getOrCreateTraceId();

        // Let the browser set multipart boundaries; do not force application/json.
        if (config.data instanceof FormData) {
            delete config.headers['Content-Type'];
        } else if (!config.headers['Content-Type']) {
            config.headers['Content-Type'] = 'application/json';
        }

        const method = config.method?.toLowerCase();
        if (method && ['post', 'put', 'patch', 'delete'].includes(method)) {
            const csrf = getCsrfToken();
            if (csrf) {
                config.headers['X-CSRF-Token'] = csrf;
            }
        }
        return config;
    },
    (error) => Promise.reject(error),
);

let refreshInFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
    if (refreshInFlight) {
        return refreshInFlight;
    }

    refreshInFlight = fetch('/api/auth/refresh', {
        method: 'POST',
        credentials: 'include',
        headers: {
            'X-CSRF-Token': getCsrfToken() ?? '',
            'X-Trace-ID': getOrCreateTraceId(),
        },
    })
        .then((response) => response.ok)
        .catch(() => false)
        .finally(() => {
            refreshInFlight = null;
        });

    return refreshInFlight;
}

/** Extract a human-readable message from API errors (RFC 7807, legacy, or plain Error). */
export function getApiErrorMessage(error: unknown, fallback = 'Request failed'): string {
    if (axios.isAxiosError(error) && error.response?.data) {
        const data = error.response.data as {
            detail?: string;
            title?: string;
            code?: string;
            error?: { message?: string };
        };
        const fromBody = data.detail || data.error?.message || data.title;
        if (fromBody) return fromBody;
    }
    if (error instanceof Error && error.message) {
        return error.message;
    }
    return fallback;
}

apiClient.interceptors.response.use(
    (response) => {
        captureTraceIdFromResponse(response as unknown as Response);
        return response;
    },
    async (error: AxiosError) => {
        if (error.response) {
            captureTraceIdFromResponse(error.response as unknown as Response);
        }

        const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

        if (error.response?.status === 401 && originalRequest && !originalRequest._retry) {
            originalRequest._retry = true;

            if (typeof window === 'undefined') {
                return Promise.reject(error);
            }

            const refreshed = await refreshSession();
            if (refreshed) {
                originalRequest.headers['X-CSRF-Token'] = getCsrfToken() ?? '';
                return apiClient(originalRequest);
            }

            window.location.href = '/login';
        }

        return Promise.reject(error);
    },
);

export default apiClient;
