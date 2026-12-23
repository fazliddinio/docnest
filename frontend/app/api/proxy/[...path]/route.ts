import { cookies } from 'next/headers';
import { NextRequest, NextResponse } from 'next/server';
import {
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    CSRF_COOKIE,
    applyAuthCookies,
    getBackendUrl,
    refreshTokensFromCookie,
    validateCsrf,
} from '@/lib/auth-server';

const MUTATING = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

function buildBackendHeaders(request: NextRequest, accessToken: string | undefined): Headers {
    const headers = new Headers();
    const contentType = request.headers.get('content-type');
    if (contentType) {
        headers.set('Content-Type', contentType);
    }
    if (accessToken) {
        headers.set('Authorization', `Bearer ${accessToken}`);
    }
    const traceId = request.headers.get('x-trace-id') || crypto.randomUUID();
    headers.set('X-Trace-ID', traceId);
    return headers;
}

function attachTraceHeader(response: NextResponse, backendResponse: Response): NextResponse {
    const traceId = backendResponse.headers.get('x-trace-id');
    if (traceId) {
        response.headers.set('X-Trace-ID', traceId);
    }
    return response;
}

async function proxyOnce(
    request: NextRequest,
    path: string,
    body: ArrayBuffer | undefined,
    accessToken: string | undefined,
): Promise<Response> {
    const backendUrl = `${getBackendUrl()}/${path}${request.nextUrl.search}`;
    const headers = buildBackendHeaders(request, accessToken);

    return fetch(backendUrl, {
        method: request.method,
        headers,
        body,
        cache: 'no-store',
    });
}

export async function GET(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> },
) {
    return handleProxy(request, (await params).path);
}

export async function POST(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> },
) {
    return handleProxy(request, (await params).path);
}

export async function PUT(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> },
) {
    return handleProxy(request, (await params).path);
}

export async function PATCH(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> },
) {
    return handleProxy(request, (await params).path);
}

export async function DELETE(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> },
) {
    return handleProxy(request, (await params).path);
}

async function handleProxy(request: NextRequest, pathParts: string[]): Promise<NextResponse> {
    if (MUTATING.has(request.method) && !(await validateCsrf(request))) {
        return NextResponse.json(
            {
                type: 'about:blank',
                title: 'Forbidden',
                status: 403,
                detail: 'CSRF validation failed',
                code: 'CSRF_ERROR',
            },
            { status: 403 },
        );
    }

    const path = pathParts.join('/');
    const cookieStore = await cookies();
    let accessToken = cookieStore.get(ACCESS_COOKIE)?.value;

    // A request body can only be read once, so buffer it here: the call may be
    // replayed after a token refresh.
    const body =
        request.method === 'GET' || request.method === 'HEAD'
            ? undefined
            : await request.arrayBuffer();

    let backendResponse = await proxyOnce(request, path, body, accessToken);

    if (backendResponse.status === 401 && cookieStore.get(REFRESH_COOKIE)?.value) {
        const refreshed = await refreshTokensFromCookie();
        if (refreshed?.accessToken) {
            accessToken = refreshed.accessToken;
            backendResponse = await proxyOnce(request, path, body, accessToken);

            const contentType = backendResponse.headers.get('content-type') || 'application/json';
            const isStream = contentType.includes('text/event-stream');

            if (isStream) {
                const streamResponse = new NextResponse(backendResponse.body, {
                    status: backendResponse.status,
                    headers: {
                        'Content-Type': contentType,
                        'Cache-Control': 'no-cache',
                        'X-Accel-Buffering': 'no',
                    },
                });
                return attachTraceHeader(
                    applyAuthCookies(streamResponse, {
                        accessToken: refreshed.accessToken,
                        expiresIn: refreshed.expiresIn,
                        csrf: refreshed.csrf,
                    }),
                    backendResponse,
                );
            }

            const payload = await backendResponse.text();
            const response = new NextResponse(payload, {
                status: backendResponse.status,
                headers: { 'Content-Type': contentType },
            });
            return attachTraceHeader(
                applyAuthCookies(response, {
                    accessToken: refreshed.accessToken,
                    expiresIn: refreshed.expiresIn,
                    csrf: refreshed.csrf,
                }),
                backendResponse,
            );
        }

        const response = NextResponse.json(
            { success: false, error: { code: 'UNAUTHORIZED', message: 'Session expired' } },
            { status: 401 },
        );
        response.cookies.delete(ACCESS_COOKIE);
        response.cookies.delete(REFRESH_COOKIE);
        response.cookies.delete(CSRF_COOKIE);
        return response;
    }

    const contentType = backendResponse.headers.get('content-type') || 'application/json';

    if (contentType.includes('text/event-stream')) {
        const streamResponse = new NextResponse(backendResponse.body, {
            status: backendResponse.status,
            headers: {
                'Content-Type': contentType,
                'Cache-Control': backendResponse.headers.get('cache-control') || 'no-cache',
                'X-Accel-Buffering': 'no',
            },
        });
        return attachTraceHeader(streamResponse, backendResponse);
    }

    const payload = await backendResponse.arrayBuffer();
    const response = new NextResponse(payload, {
        status: backendResponse.status,
        headers: { 'Content-Type': contentType },
    });
    return attachTraceHeader(response, backendResponse);
}
