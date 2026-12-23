'use client';

import {
    FileText,
    HardDrive,
    Activity,
    Users,
    Quote,
    Search,
} from 'lucide-react';
import { useAuthStore } from '@/lib/store';
import { Button } from '@/components/ui/button';
import Link from 'next/link';
import { AnimatedCard } from '@/components/ui/animated-card';
import { StatusBadge } from '@/components/documents/status-badge';
import { useDocuments, useOrganizationStats } from '@/lib/queries';
import { formatBytes, formatDate } from '@/lib/utils';

export default function DashboardPage() {
    const { user, currentOrg } = useAuthStore();
    const { data: statsData, isLoading } = useOrganizationStats(currentOrg?.id || '');
    const { data: documents } = useDocuments(currentOrg?.id || '');
    const latest = documents?.items.slice(0, 5) ?? [];

    const stats = [
        {
            title: 'Total Documents',
            value: isLoading ? '...' : statsData?.document_count.toString() || '0',
            change: 'in this organization',
            icon: FileText,
            color: 'text-blue-500',
        },
        {
            title: 'Storage Used',
            value: isLoading ? '...' : formatBytes(statsData?.storage_used_bytes || 0),
            change: 'original files',
            icon: HardDrive,
            color: 'text-cyan-500',
        },
        {
            title: 'Team Members',
            value: isLoading ? '...' : statsData?.member_count.toString() || '0',
            change: 'with access',
            icon: Users,
            color: 'text-purple-500',
        },
        {
            title: 'New Documents',
            value: isLoading ? '...' : statsData?.recent_documents.toString() || '0',
            change: 'in the last 30 days',
            icon: Activity,
            color: 'text-emerald-500',
        },
    ];

    return (
        <div className="space-y-8">
            <div className="flex items-center justify-between">
                <div>
                    <h1 className="text-3xl font-bold text-white tracking-tight">Dashboard</h1>
                    <p className="text-slate-400 mt-1">
                        Welcome back, {user?.name?.split(' ')[0] || 'User'}. Here&apos;s what&apos;s happening.
                    </p>
                </div>
                <div className="flex gap-2">
                    <Link href="/dashboard/documents">
                        <Button variant="outline" className="bg-slate-900 border-white/10 text-white hover:bg-slate-800 transition-all hover:scale-105">
                            Upload Document
                        </Button>
                    </Link>
                    <Link href="/dashboard/ask">
                        <Button className="bg-blue-600 hover:bg-blue-700 transition-all hover:scale-105 shadow-lg shadow-blue-500/20">
                            Ask AI
                        </Button>
                    </Link>
                </div>
            </div>

            {/* Stats Grid */}
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                {stats.map((stat, i) => (
                    <AnimatedCard key={i} index={i} className="glass border-white/5 bg-slate-900/40">
                        <div className="flex flex-row items-center justify-between space-y-0 pb-2 mb-2">
                            <span className="text-sm font-medium text-slate-300">
                                {stat.title}
                            </span>
                            <stat.icon className={`h-4 w-4 ${stat.color}`} />
                        </div>
                        <div>
                            <div className="text-2xl font-bold text-white">{stat.value}</div>
                            <p className="text-xs text-slate-500 mt-1">
                                {stat.change}
                            </p>
                        </div>
                    </AnimatedCard>
                ))}
            </div>

            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-7">
                {/* Latest documents */}
                <div className="col-span-4 h-full">
                    <AnimatedCard title="Latest documents" index={4} className="h-full glass border-white/5 bg-slate-900/40">
                        {latest.length === 0 ? (
                            <p className="text-sm text-slate-400">
                                Nothing here yet. Upload a document, then ask a question about it.
                            </p>
                        ) : (
                            <ul className="space-y-4">
                                {latest.map((doc) => (
                                    <li key={doc.id}>
                                        <Link
                                            href={`/dashboard/documents/${doc.id}`}
                                            className="flex items-center gap-4 rounded focus:outline-none focus:ring-2 focus:ring-blue-500"
                                        >
                                            <FileText className="h-4 w-4 flex-shrink-0 text-blue-400" aria-hidden="true" />
                                            <span className="min-w-0 flex-1">
                                                <span className="block truncate text-sm font-medium text-white">
                                                    {doc.filename}
                                                </span>
                                                <span className="text-xs text-slate-500">
                                                    {formatBytes(doc.size_bytes)} · {formatDate(doc.created_at)}
                                                </span>
                                            </span>
                                            <StatusBadge status={doc.status} />
                                        </Link>
                                    </li>
                                ))}
                            </ul>
                        )}
                    </AnimatedCard>
                </div>

                {/* How it works */}
                <div className="col-span-3 h-full">
                    <AnimatedCard title="How it works" index={5} className="h-full glass border-white/5 bg-gradient-to-br from-blue-900/20 to-slate-900/40">
                        <div className="space-y-4">
                            <div className="p-4 rounded-lg bg-blue-500/10 border border-blue-500/20">
                                <h4 className="font-semibold text-blue-400 mb-1 flex items-center gap-2">
                                    <Search className="h-4 w-4" />
                                    Hybrid search
                                </h4>
                                <p className="text-sm text-slate-300">
                                    Vector search finds passages by meaning, full-text search finds exact terms, and the two rankings are merged.
                                </p>
                            </div>
                            <div className="p-4 rounded-lg bg-purple-500/10 border border-purple-500/20">
                                <h4 className="font-semibold text-purple-400 mb-1 flex items-center gap-2">
                                    <Quote className="h-4 w-4" />
                                    Checked citations
                                </h4>
                                <p className="text-sm text-slate-300">
                                    Every citation must point to a passage that was actually retrieved. If nothing relevant is found, the app says so.
                                </p>
                            </div>
                        </div>
                    </AnimatedCard>
                </div>
            </div>
        </div>
    );
}
