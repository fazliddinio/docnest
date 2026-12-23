import { cookies } from 'next/headers';
import type { NextResponse } from 'next/server';

export const ACCESS_COOKIE = 'docnest_access_token';
export const REFRESH_COOKIE = 'docnest_refresh_token';
export const CSRF_COOKIE = 'docnest_csrf';

export function getBackendUrl(): string {
    return (
        process.env.API_URL ||
        process.env.NEXT_PUBLIC_API_URL ||
        'http://127.0.0.1:8000/api/v1'
    );
}

export function cookieOptions(maxAgeSeconds: number) {
    return {
        httpOnly: true as const,
        secure: process.env.NODE_ENV === 'production',
        sameSite: 'lax' as const,
        path: '/',
        maxAge: maxAgeSeconds,
    };
}

export function csrfCookieOptions(maxAgeSeconds: number) {
    return {
        httpOnly: false as const,
        secure: process.env.NODE_ENV === 'production',
        sameSite: 'lax' as const,
        path: '/',
        maxAge: maxAgeSeconds,
    };
}

export async function validateCsrf(request: Request): Promise<boolean> {
    const cookieStore = await cookies();
    const csrfCookie = cookieStore.get(CSRF_COOKIE)?.value;
    const csrfHeader = request.headers.get('x-csrf-token');
    return Boolean(csrfCookie && csrfHeader && csrfCookie === csrfHeader);
}

export function newCsrfToken(): string {
    return crypto.randomUUID();
}

export async function refreshTokensFromCookie(): Promise<{
    accessToken: string | null;
    expiresIn: number;
    csrf: string;
} | null> {
    const cookieStore = await cookies();
    const refreshToken = cookieStore.get(REFRESH_COOKIE)?.value;
    if (!refreshToken) {
        return null;
    }

    const backendResponse = await fetch(`${getBackendUrl()}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
    });

    if (!backendResponse.ok) {
        return null;
    }

    const payload = await backendResponse.json();
    return {
        accessToken: payload.data.access_token as string,
        expiresIn: payload.data.expires_in as number,
        csrf: newCsrfToken(),
    };
}

export function applyAuthCookies(
    response: NextResponse,
    tokens: { accessToken: string; expiresIn: number; csrf: string; refreshToken?: string },
): NextResponse {
    response.cookies.set(ACCESS_COOKIE, tokens.accessToken, cookieOptions(tokens.expiresIn || 3600));
    if (tokens.refreshToken) {
        response.cookies.set(REFRESH_COOKIE, tokens.refreshToken, cookieOptions(60 * 60 * 24 * 30));
    }
    response.cookies.set(CSRF_COOKIE, tokens.csrf, csrfCookieOptions(60 * 60 * 24 * 30));
    return response;
}
