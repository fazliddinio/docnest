import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000/api/v1';

export const apiClient = axios.create({
    baseURL: API_URL,
    headers: {
        'Content-Type': 'application/json',
    },
});

// Request interceptor to add auth token
apiClient.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
        if (typeof window !== 'undefined') {
            const token = localStorage.getItem('access_token');
            if (token) {
                config.headers.Authorization = `Bearer ${token}`;
            }
        }
        return config;
    },
    (error) => Promise.reject(error)
);

// Single in-flight refresh promise shared across concurrent 401s, so
// N parallel failing requests trigger one /auth/refresh call rather
// than N (which would mint N access tokens, where only the last wins
// and the others end up orphaned but valid until expiry).
let refreshInFlight: Promise<string | null> | null = null;

function refreshAccessToken(): Promise<string | null> {
    if (refreshInFlight) {
        return refreshInFlight;
    }
    const refreshToken = typeof window !== 'undefined'
        ? localStorage.getItem('refresh_token')
        : null;

    if (!refreshToken) {
        refreshInFlight = Promise.resolve(null);
    } else {
        refreshInFlight = axios
            .post(`${API_URL}/auth/refresh`, { refresh_token: refreshToken })
            .then((response) => {
                const { access_token } = response.data.data;
                localStorage.setItem('access_token', access_token);
                return access_token as string;
            })
            .catch(() => {
                localStorage.removeItem('access_token');
                localStorage.removeItem('refresh_token');
                return null;
            });
    }

    // Clear the gate as soon as the promise settles so the next 401
    // batch can refresh again (e.g., when a new refresh token has
    // been minted by login).
    refreshInFlight.finally(() => {
        refreshInFlight = null;
    });
    return refreshInFlight;
}

// Response interceptor to handle token refresh
apiClient.interceptors.response.use(
    (response) => response,
    async (error: AxiosError) => {
        const originalRequest = error.config as InternalAxiosRequestConfig & { _retry?: boolean };

        if (error.response?.status === 401 && originalRequest && !originalRequest._retry) {
            originalRequest._retry = true;

            if (typeof window === 'undefined') {
                return Promise.reject(error);
            }

            const newToken = await refreshAccessToken();
            if (newToken) {
                originalRequest.headers.Authorization = `Bearer ${newToken}`;
                return apiClient(originalRequest);
            }

            // Refresh failed or no refresh token — kick to login
            window.location.href = '/login';
        }

        return Promise.reject(error);
    }
);

export default apiClient;
