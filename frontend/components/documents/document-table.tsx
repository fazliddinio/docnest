'use client';

import { useState } from 'react';
import Link from 'next/link';
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow
} from '@/components/ui/table';
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuTrigger
} from '@/components/ui/dropdown-menu';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { StatusBadge } from './status-badge';
import { MoreHorizontal, Search, Trash2, RefreshCw, FileText, ChevronLeft, ChevronRight } from 'lucide-react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import apiClient from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';
import { formatDistanceToNow } from 'date-fns';
// import { useDebounce } from '@/lib/hooks/use-debounce'; 

// Mock debounce hook if missing
function useDebounceValue<T>(value: T, delay: number): T {
    const [debouncedValue, setDebouncedValue] = useState(value);
    const [lastValue, setLastValue] = useState(value);

    if (value !== lastValue) {
        setLastValue(value);
        setTimeout(() => setDebouncedValue(value), delay);
    }
    return debouncedValue;
}

export function DocumentTable() {
    const { currentOrg } = useAuthStore();
    const [search, setSearch] = useState('');
    const [page, setPage] = useState(1);
    const debouncedSearch = useDebounceValue(search, 500);
    const queryClient = useQueryClient();

    const { data, isLoading } = useQuery({
        queryKey: ['documents', currentOrg?.id, page, debouncedSearch],
        queryFn: async () => {
            if (!currentOrg) return { items: [], total: 0 };
            const params = new URLSearchParams({
                page: page.toString(),
                page_size: '10',
                ...(debouncedSearch && { search: debouncedSearch })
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
            queryClient.invalidateQueries({ queryKey: ['documents'] });
        }
    });

    const reindexMutation = useMutation({
        mutationFn: async (docId: string) => {
            await apiClient.post(`/organizations/${currentOrg?.id}/documents/${docId}/reindex`);
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['documents'] }); // Ideally specific doc update
        }
    });

    if (isLoading) {
        return (
            <div className="w-full h-64 flex items-center justify-center text-slate-500">
                Loading documents...
            </div>
        );
    }

    const documents = data?.items || [];
    const totalPages = Math.ceil((data?.total || 0) / 10);

    return (
        <div className="space-y-4">
            {/* Filters */}
            <div className="flex items-center gap-4">
                <div className="relative flex-1 max-w-sm">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-500" />
                    <Input
                        placeholder="Search documents..."
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        className="pl-9 bg-slate-900/50 border-slate-800 text-slate-200 placeholder:text-slate-500"
                    />
                </div>
            </div>

            {/* Table */}
            <div className="rounded-lg border border-slate-800 bg-slate-900/40 backdrop-blur-sm overflow-hidden">
                <Table>
                    <TableHeader>
                        <TableRow className="border-slate-800 hover:bg-slate-900/80">
                            <TableHead className="w-[300px] text-slate-400">Name</TableHead>
                            <TableHead className="text-slate-400">Status</TableHead>
                            <TableHead className="text-slate-400">Size</TableHead>
                            <TableHead className="text-slate-400">Uploaded</TableHead>
                            <TableHead className="w-[80px]"></TableHead>
                        </TableRow>
                    </TableHeader>
                    <TableBody>
                        {documents.length === 0 ? (
                            <TableRow>
                                <TableCell colSpan={5} className="h-32 text-center text-slate-500">
                                    No documents found. Upload one to get started.
                                </TableCell>
                            </TableRow>
                        ) : (
                            documents.map((doc: any) => (
                                <TableRow key={doc.id} className="border-slate-800 hover:bg-slate-800/50 group">
                                    <TableCell className="font-medium">
                                        <div className="flex items-center gap-3">
                                            <div className="h-8 w-8 rounded bg-slate-800 flex items-center justify-center text-blue-500">
                                                <FileText className="h-4 w-4" />
                                            </div>
                                            <div className="flex flex-col">
                                                <Link href={`/dashboard/documents/${doc.id}`} className="text-slate-200 truncate max-w-[200px] hover:text-blue-400 hover:underline transition-colors">
                                                    {doc.filename}
                                                </Link>
                                                <span className="text-xs text-slate-500 capitalize">{doc.category || 'General'}</span>
                                            </div>
                                        </div>
                                    </TableCell>
                                    <TableCell>
                                        <StatusBadge status={doc.status} />
                                    </TableCell>
                                    <TableCell className="text-slate-400">
                                        {(doc.size_bytes / 1024 / 1024).toFixed(2)} MB
                                    </TableCell>
                                    <TableCell className="text-slate-400">
                                        {formatDistanceToNow(new Date(doc.created_at), { addSuffix: true })}
                                    </TableCell>
                                    <TableCell>
                                        <DropdownMenu>
                                            <DropdownMenuTrigger asChild>
                                                <Button variant="ghost" size="icon" className="h-8 w-8 text-slate-500 opacity-0 group-hover:opacity-100 transition-opacity">
                                                    <MoreHorizontal className="h-4 w-4" />
                                                </Button>
                                            </DropdownMenuTrigger>
                                            <DropdownMenuContent align="end" className="bg-slate-900 border-slate-800">
                                                <DropdownMenuItem onClick={() => reindexMutation.mutate(doc.id)} className="text-slate-300 focus:bg-slate-800 font-medium">
                                                    <RefreshCw className="mr-2 h-4 w-4" />
                                                    Re-index
                                                </DropdownMenuItem>
                                                <DropdownMenuItem onClick={() => deleteMutation.mutate(doc.id)} className="text-red-400 focus:bg-red-950/20 focus:text-red-400 font-medium">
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
                            onClick={() => setPage(p => Math.max(1, p - 1))}
                            disabled={page === 1}
                            className="bg-slate-900 border-slate-800 text-slate-400 hover:text-white hover:bg-slate-800"
                        >
                            <ChevronLeft className="h-4 w-4" />
                        </Button>
                        <Button
                            variant="outline"
                            size="sm"
                            onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                            disabled={page === totalPages}
                            className="bg-slate-900 border-slate-800 text-slate-400 hover:text-white hover:bg-slate-800"
                        >
                            <ChevronRight className="h-4 w-4" />
                        </Button>
                    </div>
                </div>
            )}
        </div>
    );
}
