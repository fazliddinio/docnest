import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';
import {
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    applyAuthCookies,
    getBackendUrl,
    newCsrfToken,
} from '@/lib/auth-server';

export async function POST() {
    const cookieStore = await cookies();
    const refreshToken = cookieStore.get(REFRESH_COOKIE)?.value;

    if (!refreshToken) {
        return NextResponse.json(
            { success: false, error: { code: 'UNAUTHORIZED', message: 'No refresh token' } },
            { status: 401 },
        );
    }

    const backendResponse = await fetch(`${getBackendUrl()}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
    });

    const payload = await backendResponse.json();

    if (!backendResponse.ok) {
        const response = NextResponse.json(payload, { status: backendResponse.status });
        response.cookies.delete(ACCESS_COOKIE);
        response.cookies.delete(REFRESH_COOKIE);
        response.cookies.delete(CSRF_COOKIE);
        return response;
    }

    const { access_token, expires_in } = payload.data;
    const csrf = newCsrfToken();
    const response = NextResponse.json({
        success: true,
        data: { expires_in },
    });

    return applyAuthCookies(response, {
        accessToken: access_token,
        expiresIn: expires_in || 3600,
        csrf,
    });
}
