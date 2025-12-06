'use client';

import { useParams, useRouter } from 'next/navigation';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
    ArrowLeft,
    FileText,
    Calendar,
    HardDrive,
    Tag,
    Clock,
    Share2,
    Download,
    MoreVertical,
    Play,
    Loader2
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import { StatusBadge } from '@/components/documents/status-badge';
import apiClient from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';
import { format } from 'date-fns';
import { toast } from 'sonner';

export default function DocumentDetailPage() {
    const params = useParams();
    const router = useRouter();
    const queryClient = useQueryClient();
    const { currentOrg } = useAuthStore();
    const docId = params.id as string;

    const { data: document, isLoading } = useQuery({
        queryKey: ['document', docId],
        queryFn: async () => {
            const res = await apiClient.get(`/organizations/${currentOrg?.id}/documents/${docId}`);
            return res.data.data;
        },
        enabled: !!currentOrg && !!docId,
    });

    const processMutation = useMutation({
        mutationFn: async () => {
            const res = await apiClient.post(`/organizations/${currentOrg?.id}/documents/${docId}/process`);
            return res.data.data;
        },
        onSuccess: () => {
            toast.success('Document processed successfully!');
            queryClient.invalidateQueries({ queryKey: ['document', docId] });
        },
        onError: (error: any) => {
            toast.error(error.response?.data?.error?.message || 'Failed to process document');
        },
    });

    if (isLoading) {
        return (
            <div className="h-full flex items-center justify-center">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
            </div>
        );
    }

    if (!document) return null;

    const canProcess = document.status === 'uploaded' || document.status === 'failed';

    return (
        <div className="space-y-6 h-full flex flex-col">
            {/* Header */}
            <div className="flex items-center justify-between">
                <div className="flex items-center gap-4">
                    <Button variant="ghost" size="icon" onClick={() => router.back()} className="text-slate-400 hover:text-white">
                        <ArrowLeft className="h-5 w-5" />
                    </Button>
                    <div>
                        <h1 className="text-xl font-bold text-white flex items-center gap-3">
                            {document.filename}
                            <StatusBadge status={document.status} className="text-[10px] h-5" />
                        </h1>
                        <p className="text-sm text-slate-400 flex items-center gap-2 mt-1">
                            <Clock className="h-3 w-3" />
                            Uploaded {format(new Date(document.created_at), 'PPP p')}
                        </p>
                    </div>
                </div>
                <div className="flex gap-2">
                    {canProcess && (
                        <Button
                            size="sm"
                            className="bg-blue-600 hover:bg-blue-500 text-white"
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
                    <Button variant="secondary" size="sm" className="bg-slate-800 text-slate-300 hover:bg-slate-700">
                        <Share2 className="mr-2 h-4 w-4" />
                        Share
                    </Button>
                    <Button variant="secondary" size="sm" className="bg-slate-800 text-slate-300 hover:bg-slate-700">
                        <Download className="mr-2 h-4 w-4" />
                        Download
                    </Button>
                </div>
            </div>

            {/* Content Tabs */}
            <Tabs defaultValue="overview" className="flex-1 flex flex-col min-h-0">
                <TabsList className="bg-slate-900 border border-slate-800 w-fit">
                    <TabsTrigger value="overview">Overview</TabsTrigger>
                    <TabsTrigger value="content">Content Preview</TabsTrigger>
                    <TabsTrigger value="activity">Activity Log</TabsTrigger>
                </TabsList>

                <div className="flex-1 mt-6 grid grid-cols-1 lg:grid-cols-3 gap-6 min-h-0">

                    {/* Main Tab Area */}
                    <div className="lg:col-span-2 flex flex-col min-h-0">
                        <TabsContent value="overview" className="flex-1 space-y-6">
                            <Card className="glass border-white/5 bg-slate-900/40">
                                <CardHeader>
                                    <CardTitle className="text-white">Document Summary</CardTitle>
                                    <CardDescription>AI-generated summary of this document.</CardDescription>
                                </CardHeader>
                                <CardContent>
                                    <p className="text-slate-300 leading-relaxed">
                                        {document.summary || "No summary available for this document yet. The AI is processing it."}
                                    </p>
                                </CardContent>
                            </Card>

                            <Card className="glass border-white/5 bg-slate-900/40">
                                <CardHeader>
                                    <CardTitle className="text-white">Key Topics</CardTitle>
                                </CardHeader>
                                <CardContent>
                                    <div className="flex flex-wrap gap-2">
                                        {['Financials', 'Q4', 'Revenue', 'Growth', 'Strategy'].map(tag => (
                                            <Badge key={tag} variant="secondary" className="bg-blue-500/10 text-blue-400 hover:bg-blue-500/20">
                                                {tag}
                                            </Badge>
                                        ))}
                                    </div>
                                </CardContent>
                            </Card>
                        </TabsContent>

                        <TabsContent value="content" className="flex-1 h-full min-h-[500px]">
                            <Card className="h-full glass border-white/5 bg-slate-900/40 flex flex-col">
                                <CardHeader className="py-4 border-b border-white/5">
                                    <CardTitle className="text-base text-white">Raw Text Content</CardTitle>
                                </CardHeader>
                                <ScrollArea className="flex-1 p-6">
                                    <pre className="text-sm text-slate-400 whitespace-pre-wrap font-mono">
                                        {document.content || "Content extraction pending or failed."}
                                    </pre>
                                </ScrollArea>
                            </Card>
                        </TabsContent>

                        <TabsContent value="activity">
                            <Card className="glass border-white/5 bg-slate-900/40">
                                <CardContent className="pt-6">
                                    <div className="text-center text-slate-500 py-8">
                                        No activity recorded for this document.
                                    </div>
                                </CardContent>
                            </Card>
                        </TabsContent>
                    </div>

                    {/* Metadata Sidebar */}
                    <div className="lg:col-span-1">
                        <Card className="glass border-white/5 bg-slate-900/40 static">
                            <CardHeader>
                                <CardTitle className="text-white text-base">Metadata</CardTitle>
                            </CardHeader>
                            <CardContent className="space-y-4">
                                <div className="space-y-1">
                                    <span className="text-xs font-medium text-slate-500 uppercase">File Type</span>
                                    <div className="flex items-center gap-2 text-slate-300">
                                        <FileText className="h-4 w-4" />
                                        <span>PDF Document</span>
                                    </div>
                                </div>

                                <div className="space-y-1">
                                    <span className="text-xs font-medium text-slate-500 uppercase">Size</span>
                                    <div className="flex items-center gap-2 text-slate-300">
                                        <HardDrive className="h-4 w-4" />
                                        <span>{(document.size_bytes / 1024 / 1024).toFixed(2)} MB</span>
                                    </div>
                                </div>

                                <div className="space-y-1">
                                    <span className="text-xs font-medium text-slate-500 uppercase">Created</span>
                                    <div className="flex items-center gap-2 text-slate-300">
                                        <Calendar className="h-4 w-4" />
                                        <span>{format(new Date(document.created_at), 'PPP')}</span>
                                    </div>
                                </div>

                                <div className="pt-4 border-t border-white/5 mt-4">
                                    <span className="text-xs font-medium text-slate-500 uppercase mb-2 block">Category</span>
                                    <Badge variant="outline" className="border-slate-700 text-slate-300">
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
