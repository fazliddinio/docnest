'use client';

import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { Skeleton } from '@/components/ui/skeleton';
import { PageHeader } from '@/components/ui/page-header';
import { CreditCard, FileText, Database, MessageSquare } from 'lucide-react';
import { useAuthStore } from '@/lib/store';
import apiClient from '@/lib/api-client';

interface UsageMetric {
    current: number;
    limit: number;
    percentage: number;
}

interface CurrentUsage {
    period: {
        start: string;
        end: string;
    };
    plan: {
        name: string;
        limits: {
            max_documents: number;
            max_storage_gb: number;
            max_rag_queries_per_month: number;
        };
    };
    usage: {
        documents: UsageMetric;
        storage_gb: UsageMetric;
        rag_queries: UsageMetric;
    };
    costs: {
        embedding_tokens: number;
        llm_tokens_in: number;
        llm_tokens_out: number;
        estimated_api_cost_usd: number;
    };
}

export default function UsagePage() {
    const { currentOrg } = useAuthStore();
    const orgId = currentOrg?.id;

    const { data: usageData, isLoading } = useQuery({
        queryKey: ['usage', orgId],
        queryFn: async () => {
            if (!orgId) return null;
            const response = await apiClient.get(`/organizations/${orgId}/usage/current`);
            return response.data.data as CurrentUsage;
        },
        enabled: !!orgId,
    });

    const formatDate = (dateStr: string) => {
        return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    };

    const getIndicatorColor = (percentage: number) => {
        if (percentage >= 90) return 'bg-red-500';
        if (percentage >= 70) return 'bg-yellow-500';
        return 'bg-emerald-500';
    };

    if (isLoading) {
        return (
            <div className="space-y-6">
                <Skeleton className="h-8 w-48 bg-white/10" />
                <Skeleton className="h-36 w-full rounded-xl bg-white/5" />
                <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
                    {[1, 2, 3].map((i) => (
                        <Skeleton key={i} className="h-32 rounded-xl bg-white/5" />
                    ))}
                </div>
            </div>
        );
    }

    const usage = usageData || {
        period: { start: new Date().toISOString(), end: new Date().toISOString() },
        plan: { name: 'free', limits: { max_documents: 10, max_storage_gb: 1, max_rag_queries_per_month: 10 } },
        usage: {
            documents: { current: 0, limit: 10, percentage: 0 },
            storage_gb: { current: 0, limit: 1, percentage: 0 },
            rag_queries: { current: 0, limit: 10, percentage: 0 },
        },
        costs: { embedding_tokens: 0, llm_tokens_in: 0, llm_tokens_out: 0, estimated_api_cost_usd: 0 },
    };

    const planName = usage.plan.name.charAt(0).toUpperCase() + usage.plan.name.slice(1);

    return (
        <div className="space-y-8">
            <PageHeader
                icon={<CreditCard className="h-6 w-6" />}
                title="Usage"
                description={`Period: ${formatDate(usage.period.start)} – ${formatDate(usage.period.end)}`}
            />

            <Card className="border-blue-500/30 bg-gradient-to-br from-blue-500/15 to-cyan-500/15">
                <CardHeader>
                    <CardTitle className="text-white">{planName} plan</CardTitle>
                    <CardDescription className="text-white/60">
                        Plans are for display only: nothing is charged and the limits are not enforced.
                    </CardDescription>
                </CardHeader>
            </Card>

            {/* Usage Metrics */}
            <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
                {/* Documents */}
                <Card className="border-white/10 bg-white/5">
                    <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-lg text-white">
                            <FileText className="h-5 w-5 text-blue-400" />
                            Documents
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="mb-2 flex justify-between text-sm">
                            <span className="text-white/60">
                                {usage.usage.documents.current} / {usage.usage.documents.limit}
                            </span>
                            <span className="text-white/60">
                                {usage.usage.documents.percentage.toFixed(0)}%
                            </span>
                        </div>
                        <Progress
                            value={usage.usage.documents.percentage}
                            indicatorClassName={getIndicatorColor(usage.usage.documents.percentage)}
                        />
                    </CardContent>
                </Card>

                {/* Storage */}
                <Card className="border-white/10 bg-white/5">
                    <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-lg text-white">
                            <Database className="h-5 w-5 text-green-400" />
                            Storage
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="mb-2 flex justify-between text-sm">
                            <span className="text-white/60">
                                {usage.usage.storage_gb.current.toFixed(2)} GB / {usage.usage.storage_gb.limit} GB
                            </span>
                            <span className="text-white/60">
                                {usage.usage.storage_gb.percentage.toFixed(0)}%
                            </span>
                        </div>
                        <Progress
                            value={usage.usage.storage_gb.percentage}
                            indicatorClassName={getIndicatorColor(usage.usage.storage_gb.percentage)}
                        />
                    </CardContent>
                </Card>

                {/* RAG Queries */}
                <Card className="border-white/10 bg-white/5">
                    <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-lg text-white">
                            <MessageSquare className="h-5 w-5 text-orange-400" />
                            RAG Queries
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="mb-2 flex justify-between text-sm">
                            <span className="text-white/60">
                                {usage.usage.rag_queries.current} / {usage.usage.rag_queries.limit}
                            </span>
                            <span className="text-white/60">
                                {usage.usage.rag_queries.percentage.toFixed(0)}%
                            </span>
                        </div>
                        <Progress
                            value={usage.usage.rag_queries.percentage}
                            indicatorClassName={getIndicatorColor(usage.usage.rag_queries.percentage)}
                        />
                    </CardContent>
                </Card>
            </div>

            {/* API Costs */}
            <Card className="bg-white/5 border-white/10">
                <CardHeader>
                    <CardTitle className="text-white">API Usage & Costs</CardTitle>
                    <CardDescription className="text-white/60">
                        Estimated costs for the current period
                    </CardDescription>
                </CardHeader>
                <CardContent>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-6">
                        <div>
                            <p className="text-white/60 text-sm">Embedding Tokens</p>
                            <p className="text-2xl font-semibold text-white">{usage.costs.embedding_tokens.toLocaleString()}</p>
                        </div>
                        <div>
                            <p className="text-white/60 text-sm">LLM Input Tokens</p>
                            <p className="text-2xl font-semibold text-white">{usage.costs.llm_tokens_in.toLocaleString()}</p>
                        </div>
                        <div>
                            <p className="text-white/60 text-sm">LLM Output Tokens</p>
                            <p className="text-2xl font-semibold text-white">{usage.costs.llm_tokens_out.toLocaleString()}</p>
                        </div>
                        <div>
                            <p className="text-white/60 text-sm">Estimated Cost</p>
                            <p className="text-2xl font-semibold text-emerald-400">${usage.costs.estimated_api_cost_usd.toFixed(2)}</p>
                        </div>
                    </div>
                </CardContent>
            </Card>
        </div>
    );
}
