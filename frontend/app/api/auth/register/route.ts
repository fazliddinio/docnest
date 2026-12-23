import { NextRequest, NextResponse } from 'next/server';
import {
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    cookieOptions,
    csrfCookieOptions,
    getBackendUrl,
    newCsrfToken,
} from '@/lib/auth-server';

export async function POST(request: NextRequest) {
    const body = await request.json();
    const backendUrl = getBackendUrl();

    const backendResponse = await fetch(`${backendUrl}/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    });

    const payload = await backendResponse.json();

    if (!backendResponse.ok) {
        return NextResponse.json(payload, { status: backendResponse.status });
    }

    const { user, tokens } = payload.data;
    const csrf = newCsrfToken();
    const response = NextResponse.json({
        success: true,
        data: {
            user,
            organization: payload.data.organization,
            tokens: { expires_in: tokens.expires_in },
        },
    });

    response.cookies.set(ACCESS_COOKIE, tokens.access_token, cookieOptions(tokens.expires_in || 3600));
    response.cookies.set(
        REFRESH_COOKIE,
        tokens.refresh_token,
        cookieOptions(60 * 60 * 24 * 30),
    );
    response.cookies.set(CSRF_COOKIE, csrf, csrfCookieOptions(60 * 60 * 24 * 30));

    return response;
}
