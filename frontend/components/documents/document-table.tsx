'use client';

import { useState } from 'react';
import Link from 'next/link';
import { toast } from 'sonner';
import { formatBytes } from '@/lib/utils';
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from '@/components/ui/table';
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { StatusBadge } from './status-badge';
import { UploadModal } from './upload-modal';
import {
    MoreHorizontal,
    Search,
    Trash2,
    RefreshCw,
    FileText,
    ChevronLeft,
    ChevronRight,
    Plus,
    UploadCloud,
} from 'lucide-react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import apiClient, { getApiErrorMessage } from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';
import { formatDistanceToNow } from 'date-fns';
import { useDebouncedValue } from '@/lib/hooks/use-debounced-value';

interface DocRow {
    id: string;
    filename: string;
    status: string;
    size_bytes: number;
    created_at: string;
    category: string | null;
}

export function DocumentTable() {
    const { currentOrg } = useAuthStore();
    const [search, setSearch] = useState('');
    const [page, setPage] = useState(1);
    const [pendingDelete, setPendingDelete] = useState<DocRow | null>(null);
    const debouncedSearch = useDebouncedValue(search, 500);
    const queryClient = useQueryClient();

    const { data, isLoading } = useQuery({
        queryKey: ['documents', currentOrg?.id, page, debouncedSearch],
        queryFn: async () => {
            if (!currentOrg) return { items: [], total: 0 };
            const params = new URLSearchParams({
                page: page.toString(),
                page_size: '10',
                ...(debouncedSearch && { search: debouncedSearch }),
            });
            const res = await apiClient.get(`/organizations/${currentOrg.id}/documents?${params}`);
            return res.data.data;
        },
        enabled: !!currentOrg,
    });

    const deleteMutation = useMutation({
        mutationFn: async (docId: string) => {
            await apiClient.delete(`/organizations/${currentOrg?.id}/documents/${docId}`);
        },
        onSuccess: () => {
            toast.success('Document deleted');
            queryClient.invalidateQueries({ queryKey: ['documents'] });
        },
        onError: (error) => {
            toast.error(getApiErrorMessage(error, 'Could not delete document'));
        },
    });

    const reindexMutation = useMutation({
        mutationFn: async (docId: string) => {
            await apiClient.post(`/organizations/${currentOrg?.id}/documents/${docId}/reindex`);
        },
        onSuccess: () => {
            toast.success('Re-indexing queued');
            queryClient.invalidateQueries({ queryKey: ['documents'] });
        },
        onError: (error) => {
            toast.error(getApiErrorMessage(error, 'Could not queue re-indexing'));
        },
    });

    const documents: DocRow[] = data?.items || [];
    const totalPages = Math.ceil((data?.total || 0) / 10);
    const hasSearchOrFilter = Boolean(debouncedSearch);

    return (
        <div className="space-y-4">
            {/* Filters */}
            <div className="flex items-center gap-4">
                <div className="relative max-w-sm flex-1">
                    <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
                    <Input
                        placeholder="Search documents…"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        aria-label="Filter documents by name"
                        className="border-slate-800 bg-slate-900/50 pl-9 text-slate-200 placeholder:text-slate-500"
                    />
                </div>
            </div>

            {/* Table */}
            <div className="overflow-hidden rounded-lg border border-slate-800 bg-slate-900/40 backdrop-blur-sm">
                <Table>
                    <TableHeader>
                        <TableRow className="border-slate-800 hover:bg-slate-900/80">
                            <TableHead className="w-[300px] text-slate-400">Name</TableHead>
                            <TableHead className="text-slate-400">Status</TableHead>
                            <TableHead className="hidden text-slate-400 md:table-cell">Size</TableHead>
                            <TableHead className="hidden text-slate-400 sm:table-cell">Uploaded</TableHead>
                            <TableHead className="w-[80px]"></TableHead>
                        </TableRow>
                    </TableHeader>
                    <TableBody>
                        {isLoading ? (
                            Array.from({ length: 4 }).map((_, i) => (
                                <TableRow key={`skeleton-${i}`} className="border-slate-800">
                                    <TableCell>
                                        <div className="flex items-center gap-3">
                                            <Skeleton className="h-8 w-8 rounded bg-slate-800" />
                                            <div className="space-y-2">
                                                <Skeleton className="h-4 w-40 bg-slate-800" />
                                                <Skeleton className="h-3 w-20 bg-slate-800" />
                                            </div>
                                        </div>
                                    </TableCell>
                                    <TableCell>
                                        <Skeleton className="h-5 w-16 bg-slate-800" />
                                    </TableCell>
                                    <TableCell className="hidden md:table-cell">
                                        <Skeleton className="h-4 w-12 bg-slate-800" />
                                    </TableCell>
                                    <TableCell className="hidden sm:table-cell">
                                        <Skeleton className="h-4 w-24 bg-slate-800" />
                                    </TableCell>
                                    <TableCell />
                                </TableRow>
                            ))
                        ) : documents.length === 0 ? (
                            <TableRow>
                                <TableCell colSpan={5} className="h-72 text-center">
                                    {hasSearchOrFilter ? (
                                        <div className="flex flex-col items-center justify-center gap-2 py-8">
                                            <Search
                                                className="h-10 w-10 text-slate-600"
                                                aria-hidden="true"
                                            />
                                            <p className="text-slate-300">
                                                No documents match “{debouncedSearch}”.
                                            </p>
                                            <Button
                                                variant="link"
                                                onClick={() => setSearch('')}
                                                className="text-blue-400"
                                            >
                                                Clear search
                                            </Button>
                                        </div>
                                    ) : (
                                        <div className="flex flex-col items-center justify-center gap-3 py-8">
                                            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-blue-600/10">
                                                <UploadCloud
                                                    className="h-8 w-8 text-blue-400"
                                                    aria-hidden="true"
                                                />
                                            </div>
                                            <div>
                                                <p className="text-base font-medium text-white">
                                                    No documents yet
                                                </p>
                                                <p className="mx-auto mt-1 max-w-sm text-sm text-slate-400">
                                                    Upload a PDF, DOCX, PPTX, XLSX or TXT file to start
                                                    building your knowledge base.
                                                </p>
                                            </div>
                                            <UploadModal>
                                                <Button className="mt-2 bg-gradient-to-r from-blue-600 to-cyan-600 shadow-lg shadow-blue-500/20 hover:from-blue-700 hover:to-cyan-700">
                                                    <Plus className="mr-2 h-4 w-4" />
                                                    Upload your first document
                                                </Button>
                                            </UploadModal>
                                        </div>
                                    )}
                                </TableCell>
                            </TableRow>
                        ) : (
                            documents.map((doc) => (
                                <TableRow
                                    key={doc.id}
                                    className="group border-slate-800 hover:bg-slate-800/50"
                                >
                                    <TableCell className="font-medium">
                                        <div className="flex items-center gap-3">
                                            <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded bg-slate-800 text-blue-500">
                                                <FileText className="h-4 w-4" />
                                            </div>
                                            <div className="flex min-w-0 flex-col">
                                                <Link
                                                    href={`/dashboard/documents/${doc.id}`}
                                                    className="max-w-[200px] truncate text-slate-200 transition-colors hover:text-blue-400 hover:underline"
                                                >
                                                    {doc.filename}
                                                </Link>
                                                <span className="text-xs capitalize text-slate-500">
                                                    {doc.category || 'General'}
                                                </span>
                                            </div>
                                        </div>
                                    </TableCell>
                                    <TableCell>
                                        <StatusBadge status={doc.status as never} />
                                    </TableCell>
                                    <TableCell className="hidden text-slate-400 md:table-cell">
                                        {formatBytes(doc.size_bytes)}
                                    </TableCell>
                                    <TableCell className="hidden text-slate-400 sm:table-cell">
                                        {formatDistanceToNow(new Date(doc.created_at), {
                                            addSuffix: true,
                                        })}
                                    </TableCell>
                                    <TableCell>
                                        <DropdownMenu>
                                            <DropdownMenuTrigger asChild>
                                                <Button
                                                    variant="ghost"
                                                    size="icon"
                                                    aria-label={`Actions for ${doc.filename}`}
                                                    className="h-8 w-8 text-slate-400 hover:text-white"
                                                >
                                                    <MoreHorizontal className="h-4 w-4" />
                                                </Button>
                                            </DropdownMenuTrigger>
                                            <DropdownMenuContent
                                                align="end"
                                                className="border-slate-800 bg-slate-900"
                                            >
                                                <DropdownMenuItem
                                                    onClick={() => reindexMutation.mutate(doc.id)}
                                                    className="font-medium text-slate-300 focus:bg-slate-800"
                                                >
                                                    <RefreshCw className="mr-2 h-4 w-4" />
                                                    Re-index
                                                </DropdownMenuItem>
                                                <DropdownMenuItem
                                                    onClick={() => setPendingDelete(doc)}
                                                    className="font-medium text-red-400 focus:bg-red-950/20 focus:text-red-400"
                                                >
                                                    <Trash2 className="mr-2 h-4 w-4" />
                                                    Delete
                                                </DropdownMenuItem>
                                            </DropdownMenuContent>
                                        </DropdownMenu>
                                    </TableCell>
                                </TableRow>
                            ))
                        )}
                    </TableBody>
                </Table>
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
                <div className="flex items-center justify-between px-2">
                    <p className="text-sm text-slate-500">
                        Page {page} of {totalPages}
                    </p>
                    <div className="flex items-center gap-2">
                        <Button
                            variant="outline"
                            size="sm"
                            aria-label="Previous page"
                            onClick={() => setPage((p) => Math.max(1, p - 1))}
                            disabled={page === 1}
                            className="border-slate-800 bg-slate-900 text-slate-400 hover:bg-slate-800 hover:text-white"
                        >
                            <ChevronLeft className="h-4 w-4" />
                        </Button>
                        <Button
                            variant="outline"
                            size="sm"
                            aria-label="Next page"
                            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                            disabled={page === totalPages}
                            className="border-slate-800 bg-slate-900 text-slate-400 hover:bg-slate-800 hover:text-white"
                        >
                            <ChevronRight className="h-4 w-4" />
                        </Button>
                    </div>
                </div>
            )}

            <Dialog
                open={!!pendingDelete}
                onOpenChange={(open) => !open && setPendingDelete(null)}
            >
                <DialogContent className="border-slate-800 bg-slate-900 text-slate-50 sm:max-w-md">
                    <DialogHeader>
                        <DialogTitle>Delete document?</DialogTitle>
                        <DialogDescription className="text-slate-400">
                            “{pendingDelete?.filename}” will be removed from storage and the search index.
                            This action cannot be undone.
                        </DialogDescription>
                    </DialogHeader>
                    <DialogFooter className="gap-2 sm:gap-0">
                        <Button
                            variant="outline"
                            onClick={() => setPendingDelete(null)}
                            className="border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700"
                        >
                            Cancel
                        </Button>
                        <Button
                            onClick={() => {
                                if (pendingDelete) deleteMutation.mutate(pendingDelete.id);
                                setPendingDelete(null);
                            }}
                            className="bg-red-600 text-white hover:bg-red-700"
                        >
                            Delete
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </div>
    );
}
