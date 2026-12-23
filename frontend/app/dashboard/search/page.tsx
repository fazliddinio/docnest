'use client';

import { useState } from 'react';
import Link from 'next/link';
import { toast } from 'sonner';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { PageHeader } from '@/components/ui/page-header';
import {
    Search as SearchIcon,
    MessageSquare,
    Sparkles,
    FileText,
    Loader2,
    ArrowRight,
} from 'lucide-react';
import { useAuthStore } from '@/lib/store';
import apiClient, { getApiErrorMessage } from '@/lib/api-client';

interface SearchResult {
    chunk_id: string;
    score: number;
    document: {
        id: string;
        filename: string;
        category: string | null;
    };
    page_number: number | null;
    section_heading: string | null;
    text: string | null;
    is_table: boolean;
}

export default function SearchPage() {
    const { currentOrg } = useAuthStore();
    const [searchQuery, setSearchQuery] = useState('');
    const [searchMode, setSearchMode] = useState<'semantic' | 'keyword' | 'hybrid'>('hybrid');
    const [isSearching, setIsSearching] = useState(false);
    const [results, setResults] = useState<SearchResult[]>([]);
    const [hasSearched, setHasSearched] = useState(false);

    const handleSearch = async () => {
        if (!searchQuery.trim() || !currentOrg?.id) return;

        setIsSearching(true);
        setHasSearched(true);

        try {
            const response = await apiClient.post(`/organizations/${currentOrg.id}/search`, {
                query: searchQuery,
                mode: searchMode,
                limit: 20,
                include_chunk_text: true,
            });
            setResults(response.data.data.results || []);
        } catch (error) {
            toast.error(getApiErrorMessage(error, 'Search failed. Please try again.'));
            setResults([]);
        } finally {
            setIsSearching(false);
        }
    };

    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter') {
            handleSearch();
        }
    };

    const buildResultHref = (result: SearchResult) => {
        const params = new URLSearchParams({ chunk: result.chunk_id });
        if (result.page_number) params.set('page', String(result.page_number));
        if (result.text) params.set('highlight', result.text.slice(0, 160));
        return `/dashboard/documents/${result.document.id}?${params.toString()}`;
    };

    return (
        <div className="flex h-[calc(100vh-12rem)] flex-col lg:h-[calc(100vh-8rem)]">
            <PageHeader
                icon={<Sparkles className="h-6 w-6" />}
                title="Search"
                description="Find what you need across your indexed documents."
                actions={
                    <Link href="/dashboard/ask">
                        <Button
                            variant="outline"
                            className="border-slate-700 bg-slate-900/50 text-slate-200 hover:bg-slate-800"
                        >
                            <MessageSquare className="mr-2 h-4 w-4" />
                            Ask AI
                        </Button>
                    </Link>
                }
            />

            <div className="flex flex-1 flex-col space-y-4">
                {/* Search Bar — stacks on small screens */}
                <div className="flex flex-col gap-3 sm:flex-row">
                    <div className="relative flex-1">
                        <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-500" />
                        <Input
                            placeholder="Search your documents…"
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            onKeyDown={handleKeyDown}
                            aria-label="Search query"
                            className="h-12 bg-slate-900/50 pl-10 text-base text-white border-slate-700"
                        />
                    </div>
                    <div className="flex gap-2">
                        <Select
                            value={searchMode}
                            onValueChange={(v: 'semantic' | 'keyword' | 'hybrid') => setSearchMode(v)}
                        >
                            <SelectTrigger
                                aria-label="Search mode"
                                className="h-12 w-full bg-slate-900/50 text-white border-slate-700 sm:w-[140px]"
                            >
                                <SelectValue />
                            </SelectTrigger>
                            <SelectContent className="bg-slate-900 border-slate-700">
                                <SelectItem value="hybrid">Hybrid</SelectItem>
                                <SelectItem value="semantic">Semantic</SelectItem>
                                <SelectItem value="keyword">Keyword</SelectItem>
                            </SelectContent>
                        </Select>
                        <Button
                            onClick={handleSearch}
                            disabled={isSearching || !searchQuery.trim()}
                            className="h-12 flex-1 bg-blue-600 px-6 hover:bg-blue-700 sm:flex-initial"
                        >
                            {isSearching ? (
                                <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                            ) : (
                                'Search'
                            )}
                        </Button>
                    </div>
                </div>

                {/* Results */}
                <div className="custom-scrollbar flex-1 space-y-3 overflow-y-auto">
                    {isSearching && (
                        <div className="flex items-center justify-center py-12">
                            <Loader2 className="h-8 w-8 animate-spin text-blue-500" aria-label="Searching" />
                        </div>
                    )}

                    {!isSearching && hasSearched && results.length === 0 && (
                        <div className="py-12 text-center">
                            <SearchIcon className="mx-auto mb-4 h-12 w-12 text-slate-600" aria-hidden="true" />
                            <h3 className="text-lg font-medium text-white">No results found</h3>
                            <p className="mt-2 text-slate-400">Try a different search term or mode.</p>
                        </div>
                    )}

                    {!isSearching &&
                        results.map((result) => (
                            <Link
                                key={result.chunk_id}
                                href={buildResultHref(result)}
                                className="group block rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                            >
                                <Card className="border-slate-800 bg-slate-900/50 p-4 transition-all hover:border-blue-500/40 hover:bg-slate-900/80">
                                    <div className="mb-2 flex items-start justify-between gap-3">
                                        <div className="flex min-w-0 flex-wrap items-center gap-2">
                                            <FileText className="h-4 w-4 flex-shrink-0 text-blue-400" aria-hidden="true" />
                                            <span className="truncate font-medium text-white group-hover:text-blue-300">
                                                {result.document.filename}
                                            </span>
                                            {result.page_number && (
                                                <Badge
                                                    variant="outline"
                                                    className="border-slate-700 text-xs text-slate-300"
                                                >
                                                    Page {result.page_number}
                                                </Badge>
                                            )}
                                            {result.is_table && (
                                                <Badge
                                                    variant="outline"
                                                    className="border-purple-500/30 bg-purple-500/20 text-xs text-purple-300"
                                                >
                                                    Table
                                                </Badge>
                                            )}
                                        </div>
                                    </div>
                                    {result.section_heading && (
                                        <p className="mb-1 text-sm text-blue-300">{result.section_heading}</p>
                                    )}
                                    {result.text && (
                                        <p className="line-clamp-3 text-sm text-slate-400">{result.text}</p>
                                    )}
                                    <div className="mt-2 flex items-center gap-1 text-xs text-slate-500 opacity-0 transition-opacity group-hover:opacity-100">
                                        Open source
                                        <ArrowRight className="h-3 w-3" />
                                    </div>
                                </Card>
                            </Link>
                        ))}

                    {!hasSearched && (
                        <div className="py-12 text-center">
                            <SearchIcon className="mx-auto mb-4 h-12 w-12 text-slate-600" aria-hidden="true" />
                            <h3 className="text-lg font-medium text-white">Search your documents</h3>
                            <p className="mx-auto mt-2 max-w-sm text-slate-400">
                                Use <span className="text-blue-300">hybrid</span> for best results,{' '}
                                <span className="text-blue-300">semantic</span> for meaning-based, or{' '}
                                <span className="text-blue-300">keyword</span> for exact matches.
                            </p>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}
