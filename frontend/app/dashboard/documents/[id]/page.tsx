'use client';

import { useEffect, useMemo, useRef } from 'react';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import {
    ArrowLeft,
    FileText,
    Calendar,
    HardDrive,
    Clock,
    Link as LinkIcon,
    Download,
    Play,
    Loader2,
    FileSearch,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import { StatusBadge } from '@/components/documents/status-badge';
import { useDocument } from '@/lib/queries';
import { useAuthStore } from '@/lib/store';
import { useDocumentStatusStream } from '@/hooks/use-realtime';
import apiClient from '@/lib/api-client';
import { format } from 'date-fns';
import { toast } from 'sonner';
import { formatBytes } from '@/lib/utils';
import { useMutation, useQueryClient } from '@tanstack/react-query';

function highlightText(content: string, needle: string | null): React.ReactNode {
    if (!needle || !content) {
        return content;
    }
    const index = content.toLowerCase().indexOf(needle.toLowerCase());
    if (index === -1) {
        return content;
    }
    return (
        <>
            {content.slice(0, index)}
            <mark id="cited-span" className="rounded bg-yellow-400/30 px-1 text-yellow-100">
                {content.slice(index, index + needle.length)}
            </mark>
            {content.slice(index + needle.length)}
        </>
    );
}

export default function DocumentDetailPage() {
    const params = useParams();
    const router = useRouter();
    const searchParams = useSearchParams();
    const queryClient = useQueryClient();
    const { currentOrg } = useAuthStore();
    const docId = params.id as string;
    const chunkId = searchParams.get('chunk');
    const pageParam = searchParams.get('page');
    const highlight = searchParams.get('highlight');
    const highlightRef = useRef<HTMLElement>(null);

    const { data: document, isLoading } = useDocument(currentOrg?.id || '', docId);
    useDocumentStatusStream(currentOrg?.id || '', docId, Boolean(currentOrg && docId));

    const contentText = useMemo(() => {
        if (!document) return '';
        return document.content_preview?.first_page_text || '';
    }, [document]);

    const processMutation = useMutation({
        mutationFn: async () => {
            const res = await apiClient.post(
                `/organizations/${currentOrg?.id}/documents/${docId}/reindex`,
            );
            return res.data.data;
        },
        onSuccess: () => {
            toast.success('Document processing queued');
            queryClient.invalidateQueries({ queryKey: ['document', currentOrg?.id, docId] });
        },
        onError: (error: unknown) => {
            const message =
                (error as { response?: { data?: { detail?: string; error?: { message?: string } } } })
                    ?.response?.data?.error?.message ||
                (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
                'Failed to queue processing';
            toast.error(String(message));
        },
    });

    useEffect(() => {
        if (highlightRef.current) {
            highlightRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    }, [document, highlight, chunkId]);

    if (isLoading) {
        return (
            <div className="flex h-full items-center justify-center">
                <Loader2 className="h-8 w-8 animate-spin text-blue-500" aria-label="Loading document" />
            </div>
        );
    }

    if (!document) {
        return (
            <div className="flex h-full flex-col items-center justify-center text-center">
                <FileSearch className="mb-4 h-14 w-14 text-slate-600" aria-hidden="true" />
                <h2 className="mb-2 text-xl font-semibold text-white">Document not found</h2>
                <p className="mb-6 max-w-md text-slate-400">
                    This document may have been deleted, or you may not have access to it.
                </p>
                <Link href="/dashboard/documents">
                    <Button variant="outline" className="border-slate-700 bg-slate-900/50 text-slate-200">
                        <ArrowLeft className="mr-2 h-4 w-4" />
                        Back to Documents
                    </Button>
                </Link>
            </div>
        );
    }

    const canProcess = document.status === 'uploaded' || document.status === 'failed';
    const defaultTab = chunkId || highlight ? 'content' : 'overview';

    const handleCopyLink = async () => {
        try {
            await navigator.clipboard.writeText(window.location.href);
            toast.success('Link copied to clipboard');
        } catch {
            toast.error('Could not copy link');
        }
    };

    const handleDownload = async () => {
        try {
            const res = await apiClient.get(
                `/organizations/${currentOrg?.id}/documents/${docId}/download`,
                { responseType: 'blob' },
            );
            const blob = new Blob([res.data], { type: document.mime_type });
            const url = window.URL.createObjectURL(blob);
            const a = window.document.createElement('a');
            a.href = url;
            a.download = document.filename;
            window.document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        } catch (error) {
            const message =
                (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
                'Download failed';
            toast.error(String(message));
        }
    };

    return (
        <div className="flex h-full flex-col space-y-6">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                <div className="flex min-w-0 items-start gap-3">
                    <Button
                        variant="ghost"
                        size="icon"
                        aria-label="Go back"
                        onClick={() => router.back()}
                        className="flex-shrink-0 text-slate-300 hover:text-white"
                    >
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div className="min-w-0">
                        <h1 className="flex flex-wrap items-center gap-2 text-lg font-bold text-white sm:text-xl">
                            <span className="break-all">{document.filename}</span>
                            <StatusBadge status={document.status} className="h-5 text-[10px]" />
                        </h1>
                        <p className="mt-1 flex items-center gap-2 text-xs text-slate-300 sm:text-sm">
                            <Clock className="h-3 w-3" aria-hidden="true" />
                            Uploaded {format(new Date(document.created_at), 'PPP p')}
                        </p>
                    </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                    {canProcess && (
                        <Button
                            size="sm"
                            className="bg-blue-600 text-white hover:bg-blue-500"
                            onClick={() => processMutation.mutate()}
                            disabled={processMutation.isPending}
                        >
                            {processMutation.isPending ? (
                                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                            ) : (
                                <Play className="mr-2 h-4 w-4" />
                            )}
                            Process Document
                        </Button>
                    )}
                    <Button
                        variant="secondary"
                        size="sm"
                        onClick={handleCopyLink}
                        className="bg-slate-800 text-slate-200 hover:bg-slate-700"
                    >
                        <LinkIcon className="mr-2 h-4 w-4" />
                        Copy link
                    </Button>
                    <Button
                        variant="secondary"
                        size="sm"
                        onClick={handleDownload}
                        className="bg-slate-800 text-slate-200 hover:bg-slate-700"
                    >
                        <Download className="mr-2 h-4 w-4" />
                        Download
                    </Button>
                </div>
            </div>

            {(chunkId || pageParam) && (
                <div
                    role="status"
                    className="rounded-lg border border-blue-500/30 bg-blue-500/10 px-4 py-3 text-sm text-blue-100"
                >
                    Viewing cited source
                    {pageParam ? ` · page ${pageParam}` : ''}
                    {chunkId ? ` · chunk ${chunkId.slice(0, 8)}…` : ''}
                </div>
            )}

            <Tabs defaultValue={defaultTab} className="flex min-h-0 flex-1 flex-col">
                <TabsList className="w-fit border border-slate-800 bg-slate-900">
                    <TabsTrigger value="overview">Overview</TabsTrigger>
                    <TabsTrigger value="content">Source viewer</TabsTrigger>
                    <TabsTrigger value="activity">Activity Log</TabsTrigger>
                </TabsList>

                <div className="mt-6 grid min-h-0 flex-1 grid-cols-1 gap-6 lg:grid-cols-3">
                    <div className="flex min-h-0 flex-col lg:col-span-2">
                        <TabsContent value="overview" className="space-y-6">
                            <Card className="border-white/5 bg-slate-900/40">
                                <CardHeader>
                                    <CardTitle className="text-white">Document Summary</CardTitle>
                                    <CardDescription className="text-slate-300">
                                        Processing status and preview metadata.
                                    </CardDescription>
                                </CardHeader>
                                <CardContent className="text-slate-200">
                                    {document.error_message ? (
                                        <p className="text-red-300">{document.error_message}</p>
                                    ) : (
                                        <p>
                                            {document.content_preview?.page_count
                                                ? `${document.content_preview.page_count} pages indexed or pending.`
                                                : 'Content extraction pending.'}
                                        </p>
                                    )}
                                </CardContent>
                            </Card>
                        </TabsContent>

                        <TabsContent value="content" className="min-h-[500px] flex-1">
                            <Card className="flex h-full flex-col border-white/5 bg-slate-900/40">
                                <CardHeader className="border-b border-white/5 py-4">
                                    <CardTitle className="text-base text-white">Source viewer</CardTitle>
                                    <CardDescription className="text-slate-300">
                                        {pageParam
                                            ? `Showing content around page ${pageParam}`
                                            : 'Document text preview with cited span highlighted when available'}
                                    </CardDescription>
                                </CardHeader>
                                <ScrollArea className="flex-1 p-6">
                                    <pre
                                        ref={highlightRef as React.RefObject<HTMLPreElement>}
                                        className="whitespace-pre-wrap font-mono text-sm leading-relaxed text-slate-200"
                                    >
                                        {highlightText(contentText, highlight) ||
                                            'Content extraction pending or failed.'}
                                    </pre>
                                </ScrollArea>
                            </Card>
                        </TabsContent>

                        <TabsContent value="activity">
                            <Card className="border-white/5 bg-slate-900/40">
                                <CardContent className="pt-6">
                                    <ul className="space-y-3">
                                        {(document.processing_timeline || []).map((event) => (
                                            <li
                                                key={`${event.status}-${event.timestamp}`}
                                                className="flex items-center justify-between rounded border border-slate-800 px-3 py-2 text-sm text-slate-200"
                                            >
                                                <span className="capitalize">{event.status}</span>
                                                <span className="text-slate-400">
                                                    {format(new Date(event.timestamp), 'PPp')}
                                                </span>
                                            </li>
                                        ))}
                                        {(document.processing_timeline || []).length === 0 && (
                                            <li className="py-8 text-center text-slate-400">
                                                No activity recorded for this document.
                                            </li>
                                        )}
                                    </ul>
                                </CardContent>
                            </Card>
                        </TabsContent>
                    </div>

                    <div className="lg:col-span-1">
                        <Card className="static border-white/5 bg-slate-900/40">
                            <CardHeader>
                                <CardTitle className="text-base text-white">Metadata</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-4 text-slate-200">
                                <div>
                                    <span className="text-xs font-medium uppercase text-slate-400">File Type</span>
                                    <div className="mt-1 flex items-center gap-2">
                                        <FileText className="h-4 w-4" />
                                        <span>{document.mime_type}</span>
                                    </div>
                                </div>
                                <div>
                                    <span className="text-xs font-medium uppercase text-slate-400">Size</span>
                                    <div className="mt-1 flex items-center gap-2">
                                        <HardDrive className="h-4 w-4" />
                                        <span>{formatBytes(document.size_bytes)}</span>
                                    </div>
                                </div>
                                <div>
                                    <span className="text-xs font-medium uppercase text-slate-400">Created</span>
                                    <div className="mt-1 flex items-center gap-2">
                                        <Calendar className="h-4 w-4" />
                                        <span>{format(new Date(document.created_at), 'PPP')}</span>
                                    </div>
                                </div>
                                <div className="border-t border-white/5 pt-4">
                                    <span className="mb-2 block text-xs font-medium uppercase text-slate-400">
                                        Category
                                    </span>
                                    <Badge variant="outline" className="border-slate-700 text-slate-200">
                                        {document.category || 'Uncategorized'}
                                    </Badge>
                                </div>
                            </CardContent>
                        </Card>
                    </div>
                </div>
            </Tabs>
        </div>
    );
}
