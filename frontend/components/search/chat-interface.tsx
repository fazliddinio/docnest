'use client';

import { useState, useRef, useEffect } from 'react';
import { Send, User, Bot, Loader2, Sparkles } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area'; // Need to create this if missing
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { CitationCard } from './citation-card';
import { useMutation } from '@tanstack/react-query';
import apiClient from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';
import { cn } from '@/lib/utils';

// Simple ScrollArea fallback if we don't have it yet
function DefaultScrollArea({ className, children }: { className?: string; children: React.ReactNode }) {
    return <div className={cn("overflow-y-auto", className)}>{children}</div>;
}

interface Message {
    role: 'user' | 'assistant';
    content: string;
    citations?: any[];
}

export function ChatInterface() {
    const { currentOrg } = useAuthStore();
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const scrollRef = useRef<HTMLDivElement>(null);

    const chatMutation = useMutation({
        mutationFn: async (question: string) => {
            const res = await apiClient.post(`/organizations/${currentOrg?.id}/chat`, {
                question,
                history: messages.map(m => ({ role: m.role, content: m.content }))
            });
            return res.data.data; // Expect { answer: string, citations: [] }
        },
        onSuccess: (data) => {
            setMessages(prev => [...prev, {
                role: 'assistant',
                content: data.answer,
                citations: data.citations
            }]);
        },
        onError: () => {
            setMessages(prev => [...prev, {
                role: 'assistant',
                content: "Sorry, I encountered an error answering your question."
            }]);
        }
    });

    const handleSend = () => {
        if (!input.trim() || chatMutation.isPending) return;

        const question = input;
        setInput('');
        setMessages(prev => [...prev, { role: 'user', content: question }]);
        chatMutation.mutate(question);
    };

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages, chatMutation.isPending]);

    return (
        <div className="flex flex-col h-[calc(100vh-200px)] min-h-[500px] glass rounded-xl overflow-hidden border border-white/10">
            {/* Chat Area */}
            <div className="flex-1 overflow-y-auto p-4 space-y-6 bg-slate-950/30" ref={scrollRef}>
                {messages.length === 0 && (
                    <div className="h-full flex flex-col items-center justify-center text-center p-8 opacity-50">
                        <div className="h-16 w-16 bg-blue-500/10 rounded-full flex items-center justify-center mb-4">
                            <Sparkles className="h-8 w-8 text-blue-400" />
                        </div>
                        <h3 className="text-lg font-medium text-white">Ask DocNest AI</h3>
                        <p className="text-sm text-slate-400 max-w-sm mt-2">
                            Ask questions about your uploaded documents. I&apos;ll provide answers with citations.
                        </p>
                    </div>
                )}

                {messages.map((msg, i) => (
                    <div
                        key={i}
                        className={cn(
                            "flex gap-4 max-w-3xl mx-auto",
                            msg.role === 'user' ? "flex-row-reverse" : "flex-row"
                        )}
                    >
                        <Avatar className={cn(
                            "h-8 w-8 mt-1",
                            msg.role === 'assistant' ? "bg-blue-600" : "bg-slate-700"
                        )}>
                            <AvatarFallback className="text-white bg-transparent">
                                {msg.role === 'assistant' ? <Bot className="h-4 w-4" /> : <User className="h-4 w-4" />}
                            </AvatarFallback>
                        </Avatar>

                        <div className={cn(
                            "flex flex-col gap-2 max-w-[80%]",
                            msg.role === 'user' ? "items-end" : "items-start"
                        )}>
                            <div className={cn(
                                "p-4 rounded-2xl text-sm leading-relaxed",
                                msg.role === 'user'
                                    ? "bg-blue-600 text-white rounded-tr-sm"
                                    : "bg-slate-800/80 text-slate-200 rounded-tl-sm border border-white/5"
                            )}>
                                {msg.content}
                            </div>

                            {/* Citations Grid */}
                            {msg.citations && msg.citations.length > 0 && (
                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full mt-2">
                                    {msg.citations.map((cit, idx) => (
                                        <CitationCard
                                            key={idx}
                                            filename={cit.document_name || "Document"}
                                            pageNumber={cit.page_number}
                                            score={cit.score}
                                            text={cit.text}
                                        />
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                ))}

                {chatMutation.isPending && (
                    <div className="flex gap-4 max-w-3xl mx-auto">
                        <Avatar className="h-8 w-8 mt-1 bg-blue-600">
                            <AvatarFallback className="text-white bg-transparent">
                                <Bot className="h-4 w-4" />
                            </AvatarFallback>
                        </Avatar>
                        <div className="bg-slate-800/80 p-4 rounded-2xl rounded-tl-sm text-sm border border-white/5 flex items-center gap-2">
                            <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
                            <span className="text-slate-400">Thinking...</span>
                        </div>
                    </div>
                )}
            </div>

            {/* Input Area */}
            <div className="p-4 bg-slate-900/50 border-t border-white/5 mx-auto w-full max-w-4xl">
                <div className="relative flex items-center gap-2">
                    <Input
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={(e) => e.key === 'Enter' && handleSend()}
                        placeholder="Ask a question about your documents..."
                        className="pr-12 bg-slate-950/50 border-white/10 text-white placeholder:text-slate-600 h-12 rounded-full focus-visible:ring-blue-500/50"
                        disabled={chatMutation.isPending}
                    />
                    <Button
                        size="icon"
                        onClick={handleSend}
                        disabled={!input.trim() || chatMutation.isPending}
                        className="absolute right-1 top-1 h-10 w-10 rounded-full bg-blue-600 hover:bg-blue-500 text-white transition-all shadow-lg shadow-blue-500/20"
                    >
                        <Send className="h-4 w-4" />
                    </Button>
                </div>
                <div className="text-center mt-2">
                    <p className="text-[10px] text-slate-600">
                        AI answers are generated from your documents. Check citations for accuracy.
                    </p>
                </div>
            </div>
        </div>
    );
}
