'use client';

import { useState } from 'react';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ChatInterface } from '@/components/search/chat-interface';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card } from '@/components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Search, MessageSquare, Sparkles, FileText, Loader2 } from 'lucide-react';
import { useAuthStore } from '@/lib/store';
import apiClient from '@/lib/api-client';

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
            const response = await apiClient.post(`/api/v1/organizations/${currentOrg.id}/search`, {
                query: searchQuery,
                mode: searchMode,
                limit: 20,
                include_chunk_text: true,
            });
            setResults(response.data.data.results || []);
        } catch (error) {
            console.error('Search failed:', error);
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

    return (
        <div className="space-y-6 h-[calc(100vh-100px)] flex flex-col">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-white tracking-tight flex items-center gap-2">
                        <Sparkles className="h-6 w-6 text-blue-400" />
                        Search & AI Assistant
                    </h1>
                    <p className="text-slate-400">Find what you need or ask questions to your documents.</p>
                </div>
            </div>

            <Tabs defaultValue="search" className="flex-1 flex flex-col">
                <TabsList className="grid w-full grid-cols-2 max-w-[400px] bg-slate-900 border border-slate-800">
                    <TabsTrigger value="search" className="data-[state=active]:bg-slate-800 data-[state=active]:text-white">
                        <Search className="mr-2 h-4 w-4" />
                        Search
                    </TabsTrigger>
                    <TabsTrigger value="ask" className="data-[state=active]:bg-blue-600 data-[state=active]:text-white">
                        <MessageSquare className="mr-2 h-4 w-4" />
                        Ask AI
                    </TabsTrigger>
                </TabsList>

                <TabsContent value="search" className="flex-1 mt-6 space-y-4">
                    {/* Search Bar */}
                    <div className="flex gap-3">
                        <div className="relative flex-1">
                            <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-5 w-5 text-slate-500" />
                            <Input
                                placeholder="Search your documents..."
                                value={searchQuery}
                                onChange={(e) => setSearchQuery(e.target.value)}
                                onKeyDown={handleKeyDown}
                                className="pl-10 bg-slate-900/50 border-slate-700 text-white h-12 text-lg"
                            />
                        </div>
                        <Select value={searchMode} onValueChange={(v: 'semantic' | 'keyword' | 'hybrid') => setSearchMode(v)}>
                            <SelectTrigger className="w-[140px] bg-slate-900/50 border-slate-700 text-white">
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
                            className="bg-blue-600 hover:bg-blue-700 h-12 px-6"
                        >
                            {isSearching ? <Loader2 className="h-5 w-5 animate-spin" /> : 'Search'}
                        </Button>
                    </div>

                    {/* Results */}
                    <div className="flex-1 overflow-y-auto space-y-3">
                        {isSearching && (
                            <div className="flex items-center justify-center py-12">
                                <Loader2 className="h-8 w-8 animate-spin text-blue-500" />
                            </div>
                        )}

                        {!isSearching && hasSearched && results.length === 0 && (
                            <div className="text-center py-12">
                                <Search className="h-12 w-12 text-slate-600 mx-auto mb-4" />
                                <h3 className="text-lg font-medium text-white">No results found</h3>
                                <p className="text-slate-400 mt-2">Try a different search term or mode</p>
                            </div>
                        )}

                        {!isSearching && results.map((result) => (
                            <Card key={result.chunk_id} className="p-4 bg-slate-900/50 border-slate-800 hover:border-slate-700 transition-colors">
                                <div className="flex items-start justify-between mb-2">
                                    <div className="flex items-center gap-2">
                                        <FileText className="h-4 w-4 text-blue-400" />
                                        <span className="font-medium text-white">{result.document.filename}</span>
                                        {result.page_number && (
                                            <Badge variant="outline" className="text-xs">Page {result.page_number}</Badge>
                                        )}
                                        {result.is_table && (
                                            <Badge variant="outline" className="text-xs bg-purple-500/20 text-purple-300">Table</Badge>
                                        )}
                                    </div>
                                    <Badge className="bg-emerald-500/20 text-emerald-300 border-0">
                                        {(result.score * 100).toFixed(0)}% match
                                    </Badge>
                                </div>
                                {result.section_heading && (
                                    <p className="text-sm text-blue-300 mb-1">{result.section_heading}</p>
                                )}
                                {result.text && (
                                    <p className="text-sm text-slate-400 line-clamp-3">{result.text}</p>
                                )}
                            </Card>
                        ))}

                        {!hasSearched && (
                            <div className="text-center py-12">
                                <Search className="h-12 w-12 text-slate-600 mx-auto mb-4" />
                                <h3 className="text-lg font-medium text-white">Search Your Documents</h3>
                                <p className="text-slate-400 mt-2 max-w-sm mx-auto">
                                    Use hybrid search for best results, semantic for meaning-based, or keyword for exact matches.
                                </p>
                            </div>
                        )}
                    </div>
                </TabsContent>

                <TabsContent value="ask" className="flex-1 mt-6 h-full">
                    <ChatInterface />
                </TabsContent>
            </Tabs>
        </div>
    );
}
