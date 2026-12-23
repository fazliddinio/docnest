'use client';

import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { FileText, Search, Shield, Zap, Layout, MessageSquare, ArrowRight, CheckCircle2 } from 'lucide-react';
import { motion } from 'framer-motion';

export default function LandingPage() {
    return (
        <div className="min-h-screen bg-slate-950 text-white selection:bg-blue-500/30 overflow-x-hidden">
            {/* Header */}
            <motion.header
                initial={{ y: -100 }}
                animate={{ y: 0 }}
                transition={{ duration: 0.5 }}
                className="fixed top-0 w-full z-50 bg-slate-950/80 backdrop-blur-md border-b border-white/5"
            >
                <div className="container mx-auto px-4 h-16 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                        <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center">
                            <FileText className="h-5 w-5 text-white" />
                        </div>
                        <span className="text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-white to-slate-400">
                            DocNest
                        </span>
                    </div>

                    <nav className="hidden md:flex items-center gap-8 text-sm font-medium text-slate-400">
                        <Link href="#features" className="hover:text-white transition-colors" scroll={true}>Features</Link>
                        <Link href="#demo" className="hover:text-white transition-colors" scroll={true}>Example</Link>
                    </nav>

                    <div className="flex items-center gap-4">
                        <Link href="/login">
                            <Button variant="ghost" className="text-slate-300 hover:text-white hover:bg-white/5">
                                Sign In
                            </Button>
                        </Link>
                        <Link href="/register">
                            <Button className="bg-blue-600 hover:bg-blue-700 shadow-lg shadow-blue-500/20 hover:scale-105 transition-transform">
                                Get Started
                            </Button>
                        </Link>
                    </div>
                </div>
            </motion.header>

            <main>
                {/* Hero Section */}
                <section className="relative pt-32 pb-20 lg:pt-40 lg:pb-32 overflow-hidden">
                    {/* Background Orbs */}
                    <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[1000px] h-[600px] bg-blue-600/20 rounded-full blur-[120px] -z-10 animate-pulse" />

                    <div className="container mx-auto px-4 text-center">
                        <motion.div
                            initial={{ opacity: 0, y: 20 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: 0.2 }}
                            className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-500/10 border border-blue-500/20 text-blue-400 text-sm font-medium mb-8"
                        >
                            <span className="flex h-2 w-2 rounded-full bg-blue-400 animate-pulse" />
                            Open-source RAG project
                        </motion.div>

                        <motion.h1
                            initial={{ opacity: 0, y: 20 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: 0.3 }}
                            className="text-5xl lg:text-7xl font-bold tracking-tight mb-8 max-w-4xl mx-auto"
                        >
                            Transform Your Documents into <br />
                            <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-400 via-cyan-400 to-emerald-400">
                                Intelligent Knowledge
                            </span>
                        </motion.h1>

                        <motion.p
                            initial={{ opacity: 0, y: 20 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: 0.4 }}
                            className="text-lg text-slate-400 max-w-2xl mx-auto mb-10 leading-relaxed"
                        >
                            Upload PDFs, Word files, slides and spreadsheets, search them by meaning or by exact words, and ask questions that are answered with citations.
                        </motion.p>

                        <motion.div
                            initial={{ opacity: 0, y: 20 }}
                            animate={{ opacity: 1, y: 0 }}
                            transition={{ delay: 0.5 }}
                            className="flex items-center justify-center gap-4"
                        >
                            <Link href="/register">
                                <Button size="lg" className="h-12 px-8 text-base bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 shadow-xl shadow-blue-500/20 hover:scale-105 transition-transform">
                                    Create an account <ArrowRight className="ml-2 h-4 w-4" />
                                </Button>
                            </Link>
                            <Link href="#demo" scroll={true}>
                                <Button size="lg" variant="outline" className="h-12 px-8 text-base border-white/10 bg-white/5 hover:bg-white/10 text-white hover:scale-105 transition-transform">
                                    See an example
                                </Button>
                            </Link>
                        </motion.div>
                    </div>
                </section>

                {/* Features Grid */}
                <section id="features" className="py-20 lg:py-32 relative">
                    <div className="container mx-auto px-4">
                        <motion.div
                            initial={{ opacity: 0, y: 20 }}
                            whileInView={{ opacity: 1, y: 0 }}
                            viewport={{ once: true }}
                            className="text-center mb-16"
                        >
                            <h2 className="text-3xl font-bold mb-4">What it does</h2>
                            <p className="text-slate-400 max-w-2xl mx-auto">
                                The parts of the pipeline you can try in this app.
                            </p>
                        </motion.div>

                        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
                            {features.map((feature, i) => (
                                <motion.div
                                    key={i}
                                    initial={{ opacity: 0, y: 20 }}
                                    whileInView={{ opacity: 1, y: 0 }}
                                    viewport={{ once: true }}
                                    transition={{ delay: i * 0.1 }}
                                    whileHover={{ scale: 1.02 }}
                                    className="glass p-8 rounded-2xl border border-white/5 hover:border-white/10 transition-colors group"
                                >
                                    <div className={`h-12 w-12 rounded-lg ${feature.bg} flex items-center justify-center mb-6 group-hover:scale-110 transition-transform duration-300`}>
                                        <feature.icon className={`h-6 w-6 ${feature.color}`} />
                                    </div>
                                    <h3 className="text-xl font-semibold mb-3">{feature.title}</h3>
                                    <p className="text-slate-400 leading-relaxed">
                                        {feature.description}
                                    </p>
                                </motion.div>
                            ))}
                        </div>
                    </div>
                </section>

                {/* Demo Section */}
                <section id="demo" className="py-20 bg-slate-900/30 border-y border-white/5 relative overflow-hidden">
                    <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[500px] bg-cyan-600/10 rounded-full blur-[120px] -z-10" />
                    <div className="container mx-auto px-4">
                        <div className="grid lg:grid-cols-2 gap-12 items-center">
                            <motion.div
                                initial={{ opacity: 0, x: -50 }}
                                whileInView={{ opacity: 1, x: 0 }}
                                viewport={{ once: true }}
                            >
                                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 text-sm font-medium mb-6">
                                    <Zap className="h-4 w-4" />
                                    Example conversation
                                </div>
                                <h2 className="text-3xl lg:text-4xl font-bold mb-6">Ask your documents</h2>
                                <p className="text-slate-400 text-lg leading-relaxed mb-8">
                                    Ask in plain language, including follow-up questions. Answers come from your own files and point to the passages they rely on.
                                </p>
                                <ul className="space-y-4 mb-8">
                                    {[
                                        'Works with PDF, DOCX, PPTX, XLSX and TXT',
                                        'Citations link back to the source passage',
                                        'Follow-up questions are understood in context',
                                        'Declines when the documents have no answer'
                                    ].map((item, i) => (
                                        <li key={i} className="flex items-center gap-3 text-slate-300">
                                            <div className="h-6 w-6 rounded-full bg-cyan-500/20 flex items-center justify-center text-cyan-400">
                                                <CheckCircle2 className="h-3 w-3" />
                                            </div>
                                            {item}
                                        </li>
                                    ))}
                                </ul>
                                <Link href="/register">
                                    <Button size="lg">
                                        Try it
                                    </Button>
                                </Link>
                            </motion.div>
                            <motion.div
                                initial={{ opacity: 0, x: 50 }}
                                whileInView={{ opacity: 1, x: 0 }}
                                viewport={{ once: true }}
                                className="relative"
                            >
                                {/* Mock Chat UI */}
                                <div className="glass rounded-xl border border-white/10 p-4 shadow-2xl relative z-10 transform hover:scale-[1.01] transition-transform duration-500">
                                    <div className="flex items-center justify-between border-b border-white/5 pb-4 mb-4">
                                        <div className="flex items-center gap-3">
                                            <div className="h-8 w-8 rounded-lg bg-blue-600 flex items-center justify-center">
                                                <FileText className="h-5 w-5 text-white" />
                                            </div>
                                            <div>
                                                <h4 className="font-semibold text-sm text-white">DocNest AI</h4>
                                                <p className="text-xs text-slate-400">Online</p>
                                            </div>
                                        </div>
                                    </div>
                                    <div className="space-y-4 font-sans text-sm">
                                        <div className="flex justify-end">
                                            <div className="bg-blue-600 text-white px-4 py-2 rounded-2xl rounded-tr-sm max-w-[80%]">
                                                What were the key risks identified in the Q3 financial report?
                                            </div>
                                        </div>
                                        <div className="flex justify-start">
                                            <div className="bg-slate-800 text-slate-200 px-4 py-3 rounded-2xl rounded-tl-sm max-w-[90%] border border-white/5">
                                                <p className="mb-2">Based on the Q3 report, the primary risks include:</p>
                                                <ul className="list-disc pl-4 space-y-1 text-slate-300">
                                                    <li>Supply chain volatility in the APAC region.</li>
                                                    <li>Rising raw material costs impacting margins by 2.4%.</li>
                                                </ul>
                                                <div className="mt-3 flex gap-2">
                                                    <div className="px-2 py-1 rounded bg-slate-950 border border-white/10 text-xs text-slate-400 flex items-center gap-1">
                                                        <FileText className="h-3 w-3" /> example_q3_report.pdf (p. 14)
                                                    </div>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                    <div className="mt-4 pt-4 border-t border-white/5">
                                        <div className="h-10 bg-slate-950/50 rounded-lg border border-white/5 p-3 flex items-center">
                                            <span className="w-2 h-4 bg-blue-500 animate-pulse rounded-full"></span>
                                        </div>
                                    </div>
                                </div>
                                {/* Decorative elements behind mock */}
                                <div className="absolute top-[-20px] right-[-20px] w-full h-full border border-white/5 rounded-xl -z-10" />
                            </motion.div>
                        </div>
                    </div>
                </section>

            </main>

            {/* Footer */}
            <footer className="py-10 border-t border-white/5 bg-slate-950">
                <div className="container mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-slate-500">
                    <p>DocNest is a learning project, not a commercial service.</p>
                    <a href="https://github.com/fazliddinio/docnest" className="hover:text-blue-400 transition-colors">
                        Source code (MIT)
                    </a>
                </div>
            </footer>
        </div>
    );
}

const features = [
    {
        title: 'Hybrid Search',
        description: 'Vector search finds paraphrases, full-text search finds exact terms, and the two result lists are fused and reranked.',
        icon: Search,
        color: 'text-blue-400',
        bg: 'bg-blue-500/10'
    },
    {
        title: 'Cited Answers',
        description: 'Every citation is checked against the retrieved passages before an answer is shown.',
        icon: MessageSquare,
        color: 'text-purple-400',
        bg: 'bg-purple-500/10'
    },
    {
        title: 'Organizations and Roles',
        description: 'Each organization sees only its own documents. Members are viewers, members, admins or owners.',
        icon: Shield,
        color: 'text-emerald-400',
        bg: 'bg-emerald-500/10'
    },
    {
        title: 'Background Ingestion',
        description: 'PDF, DOCX, PPTX, XLSX and TXT files are parsed, chunked and indexed by a worker, with live status updates.',
        icon: Zap,
        color: 'text-amber-400',
        bg: 'bg-amber-500/10'
    },
    {
        title: 'Says "I don\'t know"',
        description: 'If the retrieved passages are not relevant enough to the question, DocNest declines instead of guessing.',
        icon: Layout,
        color: 'text-pink-400',
        bg: 'bg-pink-500/10'
    },
    {
        title: 'Evaluation Built In',
        description: 'A set of questions with known answers measures retrieval, refusals and citations after every change.',
        icon: CheckCircle2,
        color: 'text-cyan-400',
        bg: 'bg-cyan-500/10'
    }
];
