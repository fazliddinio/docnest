import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';
import { ACCESS_COOKIE, getBackendUrl } from '@/lib/auth-server';

export async function GET() {
    const cookieStore = await cookies();
    const accessToken = cookieStore.get(ACCESS_COOKIE)?.value;

    if (!accessToken) {
        return NextResponse.json(
            { success: false, error: { code: 'UNAUTHORIZED', message: 'Not authenticated' } },
            { status: 401 },
        );
    }

    const backendResponse = await fetch(`${getBackendUrl()}/auth/me`, {
        headers: { Authorization: `Bearer ${accessToken}` },
        cache: 'no-store',
    });

    const payload = await backendResponse.json();
    return NextResponse.json(payload, { status: backendResponse.status });
}
