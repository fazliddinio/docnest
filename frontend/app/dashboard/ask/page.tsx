'use client';

import { useState, useRef, useEffect } from 'react';
import { MessageSquare, Send, FileText, Loader2, Bot, User } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { useRAG } from '@/lib/queries';
import { useAuthStore } from '@/lib/store';
import { RAGResponse, Citation } from '@/lib/types';

interface Message {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    citations?: Citation[];
    metadata?: RAGResponse['metadata'];
}

export default function AskPage() {
    const { currentOrg } = useAuthStore();
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const messagesEndRef = useRef<HTMLDivElement>(null);

    const ragMutation = useRAG(currentOrg?.id || '');

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    const handleSend = async () => {
        if (!input.trim() || ragMutation.isPending) return;

        const userMessage: Message = {
            id: Date.now().toString(),
            role: 'user',
            content: input,
        };

        setMessages((prev) => [...prev, userMessage]);
        setInput('');

        try {
            const response = await ragMutation.mutateAsync({ question: input });

            const assistantMessage: Message = {
                id: (Date.now() + 1).toString(),
                role: 'assistant',
                content: response.answer,
                citations: response.citations,
                metadata: response.metadata,
            };

            setMessages((prev) => [...prev, assistantMessage]);
        } catch {
            const errorMessage: Message = {
                id: (Date.now() + 1).toString(),
                role: 'assistant',
                content: 'Sorry, I encountered an error processing your question. Please try again.',
            };
            setMessages((prev) => [...prev, errorMessage]);
        }
    };

    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    };

    return (
        <div className="flex flex-col h-screen">
            {/* Header */}
            <div className="p-6 border-b border-slate-800">
                <h1 className="text-2xl font-bold text-white">Ask AI</h1>
                <p className="text-slate-400 mt-1">Get AI-powered answers from your documents with source citations</p>
            </div>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
                {messages.length === 0 ? (
                    <div className="flex flex-col items-center justify-center h-full text-center">
                        <div className="h-20 w-20 rounded-full bg-blue-600/20 flex items-center justify-center mb-6">
                            <MessageSquare className="h-10 w-10 text-blue-400" />
                        </div>
                        <h3 className="text-xl font-semibold text-white mb-2">Ask anything about your documents</h3>
                        <p className="text-slate-400 max-w-md mb-8">
                            I&apos;ll search through your indexed documents and provide answers with citations to the source material.
                        </p>
                        <div className="grid grid-cols-2 gap-4 max-w-lg">
                            {[
                                'What are the key terms in my contracts?',
                                'Summarize the main findings from the reports',
                                'What are our company policies on PTO?',
                                'Find all mentions of revenue projections',
                            ].map((suggestion) => (
                                <button
                                    key={suggestion}
                                    onClick={() => setInput(suggestion)}
                                    className="p-3 text-left text-sm text-slate-300 bg-slate-900 hover:bg-slate-800 rounded-lg border border-slate-700 transition-colors"
                                >
                                    {suggestion}
                                </button>
                            ))}
                        </div>
                    </div>
                ) : (
                    messages.map((message) => (
                        <div key={message.id} className={`flex gap-4 ${message.role === 'user' ? 'justify-end' : ''}`}>
                            {message.role === 'assistant' && (
                                <div className="h-8 w-8 rounded-full bg-blue-600 flex items-center justify-center flex-shrink-0">
                                    <Bot className="h-4 w-4 text-white" />
                                </div>
                            )}
                            <div className={`max-w-2xl ${message.role === 'user' ? 'order-first' : ''}`}>
                                <Card className={`${message.role === 'user' ? 'bg-blue-600 border-blue-600' : 'bg-slate-900/50 border-slate-800'}`}>
                                    <CardContent className="p-4">
                                        <p className="text-white whitespace-pre-wrap">{message.content}</p>
                                    </CardContent>
                                </Card>

                                {/* Citations */}
                                {message.citations && message.citations.length > 0 && (
                                    <div className="mt-3 space-y-2">
                                        <p className="text-xs text-slate-500 uppercase tracking-wide">Sources</p>
                                        {message.citations.map((citation, i) => (
                                            <div
                                                key={citation.chunk_id}
                                                className="flex items-start gap-2 p-2 rounded bg-slate-900/50 border border-slate-800"
                                            >
                                                <FileText className="h-4 w-4 text-slate-500 mt-0.5 flex-shrink-0" />
                                                <div className="flex-1 min-w-0">
                                                    <div className="flex items-center gap-2">
                                                        <span className="text-sm text-slate-300 truncate">
                                                            {citation.document.filename}
                                                        </span>
                                                        {citation.page_number && (
                                                            <Badge variant="outline" className="text-xs">
                                                                p.{citation.page_number}
                                                            </Badge>
                                                        )}
                                                    </div>
                                                    <p className="text-xs text-slate-500 mt-1 line-clamp-2">
                                                        {citation.snippet}
                                                    </p>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                )}

                                {/* Metadata */}
                                {message.metadata && (
                                    <div className="mt-2 flex items-center gap-4 text-xs text-slate-500">
                                        <span>{message.metadata.chunks_used} sources used</span>
                                        <span>{message.metadata.latency_ms}ms</span>
                                        <span>{message.metadata.model}</span>
                                    </div>
                                )}
                            </div>
                            {message.role === 'user' && (
                                <div className="h-8 w-8 rounded-full bg-slate-700 flex items-center justify-center flex-shrink-0">
                                    <User className="h-4 w-4 text-white" />
                                </div>
                            )}
                        </div>
                    ))
                )}

                {ragMutation.isPending && (
                    <div className="flex gap-4">
                        <div className="h-8 w-8 rounded-full bg-blue-600 flex items-center justify-center">
                            <Bot className="h-4 w-4 text-white" />
                        </div>
                        <Card className="bg-slate-900/50 border-slate-800">
                            <CardContent className="p-4">
                                <div className="flex items-center gap-2 text-slate-400">
                                    <Loader2 className="h-4 w-4 animate-spin" />
                                    Searching documents and generating answer...
                                </div>
                            </CardContent>
                        </Card>
                    </div>
                )}

                <div ref={messagesEndRef} />
            </div>

            {/* Input */}
            <div className="p-6 border-t border-slate-800 bg-slate-950">
                <div className="flex gap-4 max-w-4xl mx-auto">
                    <Textarea
                        placeholder="Ask a question about your documents..."
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={handleKeyDown}
                        className="flex-1 min-h-[52px] max-h-[200px] resize-none bg-slate-900 border-slate-700 text-white"
                        rows={1}
                    />
                    <Button
                        onClick={handleSend}
                        disabled={!input.trim() || ragMutation.isPending}
                        className="h-[52px] px-6 bg-blue-600 hover:bg-blue-700"
                    >
                        <Send className="h-5 w-5" />
                    </Button>
                </div>
            </div>
        </div>
    );
}
