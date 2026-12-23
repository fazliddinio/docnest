import { NextResponse } from 'next/server';
import { ACCESS_COOKIE, CSRF_COOKIE, REFRESH_COOKIE } from '@/lib/auth-server';

export async function POST() {
    const response = NextResponse.json({ success: true, data: null });
    response.cookies.delete(ACCESS_COOKIE);
    response.cookies.delete(REFRESH_COOKIE);
    response.cookies.delete(CSRF_COOKIE);
    return response;
}
