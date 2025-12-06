'use client';

import { useQuery } from '@tanstack/react-query';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { CreditCard, FileText, Database, MessageSquare, Zap, ArrowUpRight } from 'lucide-react';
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

const PLAN_FEATURES = {
    free: ['10 Documents', '1 GB Storage', '10 RAG Queries/month', 'Community Support'],
    starter: ['100 Documents', '10 GB Storage', '100 RAG Queries/month', 'Email Support'],
    professional: ['1,000 Documents', '100 GB Storage', '1,000 RAG Queries/month', 'Priority Support'],
    enterprise: ['Unlimited Documents', '1 TB Storage', 'Unlimited Queries', '24/7 Support'],
};

const PLAN_PRICES = {
    free: 0,
    starter: 29,
    professional: 99,
    enterprise: 299,
};

export default function BillingPage() {
    const { currentOrg } = useAuthStore();
    const orgId = currentOrg?.id;

    const { data: usageData, isLoading } = useQuery({
        queryKey: ['usage', orgId],
        queryFn: async () => {
            if (!orgId) return null;
            const response = await apiClient.get(`/api/v1/organizations/${orgId}/usage/current`);
            return response.data.data as CurrentUsage;
        },
        enabled: !!orgId,
    });

    const formatDate = (dateStr: string) => {
        return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    };

    const getProgressColor = (percentage: number) => {
        if (percentage >= 90) return 'bg-red-500';
        if (percentage >= 70) return 'bg-yellow-500';
        return 'bg-emerald-500';
    };

    if (isLoading) {
        return (
            <div className="p-8 animate-pulse space-y-6">
                <div className="h-8 w-48 bg-white/10 rounded" />
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="h-32 bg-white/5 rounded-xl" />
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
    const planPrice = PLAN_PRICES[usage.plan.name as keyof typeof PLAN_PRICES] || 0;
    const features = PLAN_FEATURES[usage.plan.name as keyof typeof PLAN_FEATURES] || PLAN_FEATURES.free;

    return (
        <div className="p-8 space-y-8">
            {/* Header */}
            <div>
                <h1 className="text-3xl font-bold text-white">Usage & Billing</h1>
                <p className="text-white/60 mt-1">
                    Billing period: {formatDate(usage.period.start)} - {formatDate(usage.period.end)}
                </p>
            </div>

            {/* Current Plan Card */}
            <Card className="bg-gradient-to-br from-purple-500/20 to-indigo-500/20 border-purple-500/30">
                <CardHeader className="flex flex-row items-center justify-between">
                    <div>
                        <CardTitle className="text-white flex items-center gap-2">
                            <CreditCard className="w-5 h-5" />
                            Current Plan: {planName}
                        </CardTitle>
                        <CardDescription className="text-white/60">
                            {planPrice === 0 ? 'Free Forever' : `$${planPrice}/month`}
                        </CardDescription>
                    </div>
                    <Badge variant="outline" className="border-purple-400 text-purple-400">
                        Active
                    </Badge>
                </CardHeader>
                <CardContent>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                        {features.map((feature, i) => (
                            <div key={i} className="flex items-center gap-2 text-white/80">
                                <Zap className="w-4 h-4 text-purple-400" />
                                <span className="text-sm">{feature}</span>
                            </div>
                        ))}
                    </div>
                    {usage.plan.name !== 'enterprise' && (
                        <Button className="bg-purple-600 hover:bg-purple-700">
                            Upgrade Plan <ArrowUpRight className="w-4 h-4 ml-1" />
                        </Button>
                    )}
                </CardContent>
            </Card>

            {/* Usage Metrics */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                {/* Documents */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader className="pb-2">
                        <CardTitle className="text-white text-lg flex items-center gap-2">
                            <FileText className="w-5 h-5 text-blue-400" />
                            Documents
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="flex justify-between text-sm mb-2">
                            <span className="text-white/60">
                                {usage.usage.documents.current} / {usage.usage.documents.limit}
                            </span>
                            <span className="text-white/60">{usage.usage.documents.percentage.toFixed(0)}%</span>
                        </div>
                        <Progress
                            value={usage.usage.documents.percentage}
                            className={`h-2 ${getProgressColor(usage.usage.documents.percentage)}`}
                        />
                    </CardContent>
                </Card>

                {/* Storage */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader className="pb-2">
                        <CardTitle className="text-white text-lg flex items-center gap-2">
                            <Database className="w-5 h-5 text-green-400" />
                            Storage
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="flex justify-between text-sm mb-2">
                            <span className="text-white/60">
                                {usage.usage.storage_gb.current.toFixed(2)} GB / {usage.usage.storage_gb.limit} GB
                            </span>
                            <span className="text-white/60">{usage.usage.storage_gb.percentage.toFixed(0)}%</span>
                        </div>
                        <Progress
                            value={usage.usage.storage_gb.percentage}
                            className={`h-2 ${getProgressColor(usage.usage.storage_gb.percentage)}`}
                        />
                    </CardContent>
                </Card>

                {/* RAG Queries */}
                <Card className="bg-white/5 border-white/10">
                    <CardHeader className="pb-2">
                        <CardTitle className="text-white text-lg flex items-center gap-2">
                            <MessageSquare className="w-5 h-5 text-orange-400" />
                            RAG Queries
                        </CardTitle>
                    </CardHeader>
                    <CardContent>
                        <div className="flex justify-between text-sm mb-2">
                            <span className="text-white/60">
                                {usage.usage.rag_queries.current} / {usage.usage.rag_queries.limit}
                            </span>
                            <span className="text-white/60">{usage.usage.rag_queries.percentage.toFixed(0)}%</span>
                        </div>
                        <Progress
                            value={usage.usage.rag_queries.percentage}
                            className={`h-2 ${getProgressColor(usage.usage.rag_queries.percentage)}`}
                        />
                    </CardContent>
                </Card>
            </div>

            {/* API Costs */}
            <Card className="bg-white/5 border-white/10">
                <CardHeader>
                    <CardTitle className="text-white">API Usage & Costs</CardTitle>
                    <CardDescription className="text-white/60">
                        Estimated costs for the current billing period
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
