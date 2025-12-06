'use client';

import {
    FileText,
    HardDrive,
    Activity,
    Users,
    ArrowUpRight,
    Clock
} from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useAuthStore } from '@/lib/store';
import { Button } from '@/components/ui/button';
import Link from 'next/link';
import { AnimatedCard } from '@/components/ui/animated-card';
import { useOrganizationStats } from '@/lib/queries';
import { motion } from 'framer-motion';

export default function DashboardPage() {
    const { user, currentOrg } = useAuthStore();
    const { data: statsData, isLoading } = useOrganizationStats(currentOrg?.id || '');

    const formatBytes = (bytes: number) => {
        if (bytes === 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    };

    const stats = [
        {
            title: 'Total Documents',
            value: isLoading ? '...' : statsData?.document_count.toString() || '0',
            change: '+12% from last month', // Placeholder for now
            icon: FileText,
            color: 'text-blue-500',
        },
        {
            title: 'Storage Used',
            value: isLoading ? '...' : formatBytes(statsData?.storage_used_bytes || 0),
            change: 'of unlimited', // Changed to reflect plan
            icon: HardDrive,
            color: 'text-cyan-500',
        },
        {
            title: 'Team Members',
            value: isLoading ? '...' : statsData?.member_count.toString() || '0',
            change: 'Active users',
            icon: Users,
            color: 'text-purple-500',
        },
        {
            title: 'Recent Docs',
            value: isLoading ? '...' : statsData?.recent_documents.toString() || '0',
            change: 'in last 30 days',
            icon: Activity,
            color: 'text-emerald-500',
        },
    ];

    const recentActivity = [
        {
            user: 'System',
            action: 'updated',
            target: 'Dashboard stats loaded',
            time: 'Just now',
        },
        // Placeholder - real activity log would require another endpoint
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
                    <Link href="/dashboard/search">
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
                {/* Activity Feed */}
                <div className="col-span-4 h-full">
                    <AnimatedCard title="Recent Activity" index={4} className="h-full glass border-white/5 bg-slate-900/40">
                        <div className="space-y-8">
                            {recentActivity.map((activity, i) => (
                                <div key={i} className="flex items-center">
                                    <div className="h-9 w-9 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center">
                                        <Clock className="h-4 w-4 text-slate-400" />
                                    </div>
                                    <div className="ml-4 space-y-1">
                                        <p className="text-sm font-medium text-white leading-none">
                                            {activity.user}
                                            <span className="text-slate-400 font-normal"> {activity.action} </span>
                                            {activity.target}
                                        </p>
                                        <p className="text-xs text-slate-500">
                                            {activity.time}
                                        </p>
                                    </div>
                                </div>
                            ))}
                        </div>
                    </AnimatedCard>
                </div>

                {/* Quick Actions / Tips */}
                <div className="col-span-3 h-full">
                    <AnimatedCard title="Did you know?" index={5} className="h-full glass border-white/5 bg-gradient-to-br from-blue-900/20 to-slate-900/40">
                        <div className="space-y-4">
                            <div className="p-4 rounded-lg bg-blue-500/10 border border-blue-500/20">
                                <h4 className="font-semibold text-blue-400 mb-1 flex items-center gap-2">
                                    <Activity className="h-4 w-4" />
                                    Smart Indexing
                                </h4>
                                <p className="text-sm text-slate-300">
                                    DocNest automatically extracts tables and images from your PDFs for better search results.
                                </p>
                            </div>
                            <div className="p-4 rounded-lg bg-purple-500/10 border border-purple-500/20">
                                <h4 className="font-semibold text-purple-400 mb-1 flex items-center gap-2">
                                    <ArrowUpRight className="h-4 w-4" />
                                    Export Citations
                                </h4>
                                <p className="text-sm text-slate-300">
                                    You can now copy citations directly to your clipboard in MLA or APA format.
                                </p>
                            </div>
                        </div>
                    </AnimatedCard>
                </div>
            </div>
        </div>
    );
}
