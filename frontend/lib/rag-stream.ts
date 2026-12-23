import { getOrCreateTraceId, captureTraceIdFromResponse } from '@/lib/observability';
import type { Citation, RAGResponse } from '@/lib/types';

const CSRF_COOKIE = 'docnest_csrf';

function getCsrfToken(): string | null {
    if (typeof document === 'undefined') {
        return null;
    }
    const match = document.cookie.match(new RegExp(`(?:^|; )${CSRF_COOKIE}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : null;
}

export type RAGStreamEvent =
    | { type: 'metadata'; chunks_retrieved: number; chunks_used: number; refused?: boolean }
    | { type: 'token'; content: string }
    | {
          type: 'done';
          answer: string;
          citations: string[];
          sources: Array<{
              chunk_id: string;
              doc_id: string;
              filename: string;
              page_number: number | null;
              section_heading: string | null;
              snippet: string;
              score: number;
          }>;
          model?: string;
          tokens_in?: number | null;
          tokens_out?: number | null;
      }
    | { type: 'latency_ms'; latency_ms: number }
    | { type: 'error'; code?: string; detail: string };

export interface RAGStreamResult {
    answer: string;
    citations: Citation[];
    metadata: RAGResponse['metadata'];
}

function mapSourcesToCitations(
    rawSources: Extract<RAGStreamEvent, { type: 'done' }>['sources'],
): Citation[] {
    return rawSources.map((source) => ({
        chunk_id: source.chunk_id,
        document: {
            id: source.doc_id,
            filename: source.filename,
        },
        page_number: source.page_number,
        section_heading: source.section_heading,
        snippet: source.snippet,
        relevance_score: source.score,
    }));
}

export async function streamRagAnswer(
    orgId: string,
    params: { question: string; filters?: object; config?: object },
    handlers: {
        onToken: (token: string) => void;
        onMetadata?: (event: Extract<RAGStreamEvent, { type: 'metadata' }>) => void;
    },
): Promise<RAGStreamResult> {
    const response = await fetch(`/api/proxy/organizations/${orgId}/rag/answer/stream`, {
        method: 'POST',
        credentials: 'include',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRF-Token': getCsrfToken() ?? '',
            'X-Trace-ID': getOrCreateTraceId(),
        },
        body: JSON.stringify(params),
    });

    captureTraceIdFromResponse(response);

    if (!response.ok) {
        let detail = `RAG stream failed (${response.status})`;
        try {
            const body = await response.json();
            detail = body.detail || body.title || body.error?.message || detail;
        } catch {
            /* ignore */
        }
        throw new Error(detail);
    }

    if (!response.body) {
        throw new Error('RAG stream returned no body');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let answer = '';
    let citations: Citation[] = [];
    let metadata: RAGResponse['metadata'] = {
        chunks_retrieved: 0,
        chunks_used: 0,
        model: 'unknown',
        tokens_in: null,
        tokens_out: null,
        latency_ms: 0,
        cost_usd: null,
    };

    while (true) {
        const { done, value } = await reader.read();
        if (done) {
            break;
        }

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n\n');
        buffer = parts.pop() ?? '';

        for (const part of parts) {
            const line = part.trim();
            if (!line.startsWith('data:')) {
                continue;
            }
            const payload = line.slice(5).trim();
            if (!payload) {
                continue;
            }

            const event = JSON.parse(payload) as RAGStreamEvent;

            if (event.type === 'metadata') {
                metadata = {
                    ...metadata,
                    chunks_retrieved: event.chunks_retrieved,
                    chunks_used: event.chunks_used,
                };
                handlers.onMetadata?.(event);
            } else if (event.type === 'token') {
                answer += event.content;
                handlers.onToken(event.content);
            } else if (event.type === 'done') {
                answer = event.answer;
                citations = mapSourcesToCitations(event.sources);
                metadata = {
                    ...metadata,
                    model: event.model ?? metadata.model,
                    tokens_in: event.tokens_in ?? null,
                    tokens_out: event.tokens_out ?? null,
                };
            } else if (event.type === 'latency_ms') {
                metadata = { ...metadata, latency_ms: event.latency_ms };
            } else if (event.type === 'error') {
                throw new Error(event.detail || 'Answer generation failed');
            }
        }
    }

    return { answer, citations, metadata };
}

/** Parse inline [doc_id:chunk_id] markers from RAG answer text. */
export const CITATION_MARKER =
    /\[([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}):([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\]/g;

export function buildCitationHref(
    docId: string,
    chunkId: string,
    pageNumber?: number | null,
    highlight?: string,
): string {
    const params = new URLSearchParams({ chunk: chunkId });
    if (pageNumber) {
        params.set('page', String(pageNumber));
    }
    if (highlight) {
        params.set('highlight', highlight.slice(0, 160));
    }
    return `/dashboard/documents/${docId}?${params.toString()}`;
}
