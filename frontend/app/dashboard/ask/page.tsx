'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';
import {
    MessageSquare,
    Send,
    Loader2,
    Bot,
    User,
    Trash2,
    Copy,
    Sparkles,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Card, CardContent } from '@/components/ui/card';
import { useAuthStore } from '@/lib/store';
import { getApiErrorMessage } from '@/lib/api-client';
import { streamRagAnswer } from '@/lib/rag-stream';
import { AnswerWithCitations, CitationList } from '@/components/rag/citation-markers';
import type { Citation, RAGResponse } from '@/lib/types';
import { reportClientError } from '@/lib/observability';

interface Message {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    citations?: Citation[];
    metadata?: RAGResponse['metadata'];
    isStreaming?: boolean;
}

const SUGGESTIONS = [
    'What are the key terms in my contracts?',
    'Summarize the main findings from the reports',
    'What are our company policies on PTO?',
    'Find all mentions of revenue projections',
];

export default function AskPage() {
    const { currentOrg } = useAuthStore();
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const [isStreaming, setIsStreaming] = useState(false);
    const messagesEndRef = useRef<HTMLDivElement>(null);
    const inputRef = useRef<HTMLTextAreaElement>(null);
    const liveRegionRef = useRef<HTMLDivElement>(null);

    const scrollToBottom = useCallback(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, []);

    useEffect(() => {
        scrollToBottom();
    }, [messages, scrollToBottom]);

    const submitQuestion = useCallback(
        async (question: string) => {
            if (!question.trim() || isStreaming || !currentOrg?.id) return;

            const userMessage: Message = {
                id: `${Date.now()}-user`,
                role: 'user',
                content: question,
            };
            const assistantId = `${Date.now()}-assistant`;

            setMessages((prev) => [
                ...prev,
                userMessage,
                { id: assistantId, role: 'assistant', content: '', isStreaming: true },
            ]);
            setInput('');
            setIsStreaming(true);

            try {
                const result = await streamRagAnswer(
                    currentOrg.id,
                    { question },
                    {
                        onToken: (token) => {
                            setMessages((prev) =>
                                prev.map((message) =>
                                    message.id === assistantId
                                        ? { ...message, content: message.content + token }
                                        : message,
                                ),
                            );
                            if (liveRegionRef.current) {
                                liveRegionRef.current.textContent = `Answer updating… ${token.slice(-40)}`;
                            }
                        },
                    },
                );

                setMessages((prev) =>
                    prev.map((message) =>
                        message.id === assistantId
                            ? {
                                  ...message,
                                  content: result.answer,
                                  citations: result.citations,
                                  metadata: result.metadata,
                                  isStreaming: false,
                              }
                            : message,
                    ),
                );
            } catch (error) {
                reportClientError(error, { surface: 'ask-stream' });
                setMessages((prev) =>
                    prev.map((message) =>
                        message.id === assistantId
                            ? {
                                  ...message,
                                  content: getApiErrorMessage(
                                      error,
                                      'Sorry, I encountered an error processing your question. Please try again.',
                                  ),
                                  isStreaming: false,
                              }
                            : message,
                    ),
                );
            } finally {
                setIsStreaming(false);
                inputRef.current?.focus();
            }
        },
        [currentOrg, isStreaming],
    );

    const handleSend = () => void submitQuestion(input);

    const handleSuggestion = (suggestion: string) => {
        setInput(suggestion);
        void submitQuestion(suggestion);
    };

    const handleKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    };

    const handleClear = () => {
        if (isStreaming) return;
        setMessages([]);
        setInput('');
        inputRef.current?.focus();
    };

    const handleCopy = async (text: string) => {
        try {
            await navigator.clipboard.writeText(text);
            toast.success('Answer copied to clipboard');
        } catch {
            toast.error('Could not copy to clipboard');
        }
    };

    return (
        <div className="flex h-[calc(100vh-8rem)] flex-col lg:h-[calc(100vh-6rem)]">
            {/* Header */}
            <div className="flex flex-col gap-3 border-b border-slate-800 pb-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                    <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-white sm:text-3xl">
                        <Sparkles className="h-6 w-6 text-blue-400" />
                        Ask AI
                    </h1>
                    <p className="mt-1 text-sm text-slate-300 sm:text-base">
                        Streaming answers with inline citations linked to source documents.
                    </p>
                </div>
                {messages.length > 0 && (
                    <Button
                        variant="outline"
                        size="sm"
                        onClick={handleClear}
                        disabled={isStreaming}
                        className="self-start border-slate-700 bg-slate-900/50 text-slate-200 hover:bg-slate-800 sm:self-auto"
                    >
                        <Trash2 className="mr-2 h-4 w-4" />
                        Clear chat
                    </Button>
                )}
            </div>

            <div
                ref={liveRegionRef}
                aria-live="polite"
                aria-atomic="false"
                className="sr-only"
            />

            {/* Messages */}
            <div
                className="custom-scrollbar flex-1 space-y-6 overflow-y-auto py-6"
                role="log"
                aria-label="Chat messages"
                aria-relevant="additions text"
            >
                {messages.length === 0 ? (
                    <div className="flex h-full flex-col items-center justify-center px-4 text-center">
                        <div className="mb-6 flex h-20 w-20 items-center justify-center rounded-full bg-blue-600/20">
                            <MessageSquare className="h-10 w-10 text-blue-400" aria-hidden="true" />
                        </div>
                        <h2 className="mb-2 text-xl font-semibold text-white">
                            Ask anything about your documents
                        </h2>
                        <p className="mb-8 max-w-md text-slate-300">
                            Click a suggestion to ask instantly, or type your own question.
                        </p>
                        <div className="grid w-full max-w-2xl grid-cols-1 gap-3 sm:grid-cols-2">
                            {SUGGESTIONS.map((suggestion) => (
                                <button
                                    key={suggestion}
                                    type="button"
                                    aria-label={`Ask: ${suggestion}`}
                                    onClick={() => handleSuggestion(suggestion)}
                                    className="rounded-lg border border-slate-700 bg-slate-900 p-4 text-left text-sm text-slate-200 transition-all hover:border-blue-500/40 hover:bg-slate-800 hover:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                                >
                                    <span className="line-clamp-2">{suggestion}</span>
                                </button>
                            ))}
                        </div>
                    </div>
                ) : (
                    messages.map((message) => (
                        <div
                            key={message.id}
                            className={`flex gap-3 sm:gap-4 ${message.role === 'user' ? 'justify-end' : ''}`}
                        >
                            {message.role === 'assistant' && (
                                <div
                                    className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-blue-600"
                                    aria-hidden="true"
                                >
                                    <Bot className="h-4 w-4 text-white" />
                                </div>
                            )}
                            <div
                                className={`max-w-[85%] sm:max-w-2xl ${message.role === 'user' ? 'order-first' : ''}`}
                            >
                                <Card
                                    className={
                                        message.role === 'user'
                                            ? 'border-blue-600 bg-blue-600'
                                            : 'border-slate-800 bg-slate-900/50'
                                    }
                                >
                                    <CardContent className="p-4">
                                        {message.role === 'assistant' ? (
                                            <AnswerWithCitations
                                                content={message.content || (message.isStreaming ? '…' : '')}
                                                citations={message.citations}
                                                className="whitespace-pre-wrap text-white"
                                            />
                                        ) : (
                                            <p className="whitespace-pre-wrap text-white">{message.content}</p>
                                        )}
                                        {message.isStreaming && (
                                            <span className="mt-2 inline-flex items-center gap-2 text-sm text-slate-300">
                                                <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                                                Streaming…
                                            </span>
                                        )}
                                    </CardContent>
                                </Card>

                                {message.citations && message.citations.length > 0 && (
                                    <CitationList citations={message.citations} />
                                )}

                                {message.role === 'assistant' && !message.isStreaming && message.content && (
                                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                                        <div className="flex flex-wrap items-center gap-3">
                                            {message.metadata && (
                                                <>
                                                    <span>
                                                        {message.metadata.chunks_used}{' '}
                                                        {message.metadata.chunks_used === 1 ? 'source' : 'sources'}
                                                    </span>
                                                    <span>{message.metadata.latency_ms}ms</span>
                                                    <span className="hidden sm:inline">{message.metadata.model}</span>
                                                </>
                                            )}
                                        </div>
                                        <Button
                                            variant="ghost"
                                            size="sm"
                                            onClick={() => handleCopy(message.content)}
                                            className="h-7 gap-1 px-2 text-xs text-slate-400 hover:text-white"
                                        >
                                            <Copy className="h-3 w-3" />
                                            Copy
                                        </Button>
                                    </div>
                                )}
                            </div>
                            {message.role === 'user' && (
                                <div
                                    className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-slate-700"
                                    aria-hidden="true"
                                >
                                    <User className="h-4 w-4 text-white" />
                                </div>
                            )}
                        </div>
                    ))
                )}
                <div ref={messagesEndRef} />
            </div>

            {/* Composer */}
            <div className="border-t border-slate-800 bg-slate-950/60 pt-4">
                <div className="mx-auto flex max-w-4xl items-end gap-2 sm:gap-4">
                    <label htmlFor="ask-input" className="sr-only">
                        Ask a question about your documents
                    </label>
                    <Textarea
                        id="ask-input"
                        ref={inputRef}
                        placeholder="Ask a question about your documents… (Enter to send, Shift+Enter for newline)"
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={handleKeyDown}
                        className="max-h-[200px] min-h-[52px] flex-1 resize-none border-slate-700 bg-slate-900 text-white"
                        rows={1}
                        disabled={isStreaming}
                    />
                    <Button
                        onClick={handleSend}
                        disabled={!input.trim() || isStreaming}
                        aria-label="Send question"
                        className="h-[52px] bg-blue-600 px-4 hover:bg-blue-700 sm:px-6"
                    >
                        {isStreaming ? (
                            <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                        ) : (
                            <Send className="h-5 w-5" aria-hidden="true" />
                        )}
                    </Button>
                </div>
            </div>
        </div>
    );
}
