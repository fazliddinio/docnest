import Link from 'next/link';
import type { ReactNode } from 'react';
import { CITATION_MARKER, buildCitationHref } from '@/lib/rag-stream';
import type { Citation } from '@/lib/types';

interface AnswerWithCitationsProps {
    content: string;
    citations?: Citation[];
    className?: string;
}

function citationMeta(
    docId: string,
    chunkId: string,
    citations?: Citation[],
): { filename: string; pageNumber: number | null } {
    const match = citations?.find(
        (citation) => citation.document.id === docId && citation.chunk_id === chunkId,
    );
    return {
        filename: match?.document.filename ?? 'Source',
        pageNumber: match?.page_number ?? null,
    };
}

export function AnswerWithCitations({ content, citations, className }: AnswerWithCitationsProps) {
    const parts: ReactNode[] = [];
    let lastIndex = 0;
    let match: RegExpExecArray | null;
    let index = 0;

    const regex = new RegExp(CITATION_MARKER.source, 'g');
    while ((match = regex.exec(content)) !== null) {
        const [marker, docId, chunkId] = match;
        if (match.index > lastIndex) {
            parts.push(content.slice(lastIndex, match.index));
        }

        const meta = citationMeta(docId, chunkId, citations);
        parts.push(
            <Link
                key={`${docId}-${chunkId}-${index}`}
                href={buildCitationHref(docId, chunkId, meta.pageNumber)}
                className="mx-0.5 inline-flex items-center rounded bg-blue-500/20 px-1.5 py-0.5 text-xs font-medium text-blue-300 underline-offset-2 hover:bg-blue-500/30 hover:underline focus:outline-none focus:ring-2 focus:ring-blue-500"
                title={`${meta.filename}${meta.pageNumber ? `, p.${meta.pageNumber}` : ''}`}
            >
                [{index + 1}]
            </Link>,
        );

        lastIndex = match.index + marker.length;
        index += 1;
    }

    if (lastIndex < content.length) {
        parts.push(content.slice(lastIndex));
    }

    return <p className={className}>{parts.length > 0 ? parts : content}</p>;
}

interface CitationListProps {
    citations: Citation[];
}

export function CitationList({ citations }: CitationListProps) {
    return (
        <div className="mt-3 space-y-2">
            <p className="text-xs uppercase tracking-wide text-slate-400">Sources</p>
            <ul className="space-y-2" aria-label="Answer sources">
                {citations.map((citation, index) => (
                    <li key={citation.chunk_id}>
                        <Link
                            href={buildCitationHref(
                                citation.document.id,
                                citation.chunk_id,
                                citation.page_number,
                                citation.snippet,
                            )}
                            className="flex items-start gap-2 rounded border border-slate-800 bg-slate-900/50 p-2 transition-colors hover:border-blue-500/40 hover:bg-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        >
                            <span className="mt-0.5 flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full bg-blue-500/20 text-xs font-semibold text-blue-300">
                                {index + 1}
                            </span>
                            <span className="min-w-0 flex-1">
                                <span className="block truncate text-sm text-slate-200">
                                    {citation.document.filename}
                                    {citation.page_number ? ` · p.${citation.page_number}` : ''}
                                </span>
                                <span className="mt-1 line-clamp-2 text-xs text-slate-400">
                                    {citation.snippet}
                                </span>
                            </span>
                        </Link>
                    </li>
                ))}
            </ul>
        </div>
    );
}
