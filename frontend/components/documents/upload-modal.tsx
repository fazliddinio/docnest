'use client';

import { useCallback, useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { Upload, X, File as FileIcon, Loader2, AlertCircle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
    Dialog,
    DialogContent,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from '@/components/ui/dialog';
import { Progress } from '@/components/ui/progress';
import { useToast } from '@/components/ui/use-toast';
import { formatBytes } from '@/lib/utils';
import { useUploadDocument } from '@/lib/queries';
import { getApiErrorMessage } from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';
import { StatusBadge } from '@/components/documents/status-badge';
import type { DocStatus } from '@/lib/types';

interface QueuedFile {
    file: File;
    progress: number;
    status: 'queued' | 'uploading' | 'processing' | 'done' | 'error';
    error?: string;
    docStatus?: DocStatus;
}

export function UploadModal({ children }: { children: React.ReactNode }) {
    const [open, setOpen] = useState(false);
    const [queue, setQueue] = useState<QueuedFile[]>([]);
    const { toast } = useToast();
    const { currentOrg } = useAuthStore();
    const uploadDocument = useUploadDocument(currentOrg?.id || '');

    const onDrop = useCallback((acceptedFiles: File[]) => {
        setQueue((prev) => [
            ...prev,
            ...acceptedFiles.map((file) => ({
                file,
                progress: 0,
                status: 'queued' as const,
            })),
        ]);
    }, []);

    const { getRootProps, getInputProps, isDragActive } = useDropzone({
        onDrop,
        maxSize: 10 * 1024 * 1024,
        accept: {
            'application/pdf': ['.pdf'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
            'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
            'text/plain': ['.txt'],
        },
    });

    const updateQueueItem = (index: number, patch: Partial<QueuedFile>) => {
        setQueue((prev) => prev.map((item, i) => (i === index ? { ...item, ...patch } : item)));
    };

    const handleUpload = async () => {
        if (!currentOrg) return;

        let successCount = 0;

        for (let index = 0; index < queue.length; index += 1) {
            const item = queue[index];
            if (item.status === 'done' || item.status === 'processing') continue;

            updateQueueItem(index, { status: 'uploading', progress: 0, error: undefined });

            try {
                const uploaded = await uploadDocument.mutateAsync({
                    file: item.file,
                    onProgress: (progress) => updateQueueItem(index, { progress }),
                });
                successCount += 1;
                updateQueueItem(index, {
                    status: 'processing',
                    progress: 100,
                    docStatus: uploaded.status,
                });
            } catch (error: unknown) {
                const message = getApiErrorMessage(error, 'Upload failed');
                updateQueueItem(index, { status: 'error', error: message });
                toast({
                    title: 'Upload failed',
                    description: message,
                    variant: 'destructive',
                });
            }
        }

        if (successCount > 0) {
            toast({
                title: 'Upload complete',
                description: 'Files are being parsed and indexed.',
            });
        }
    };

    const isUploading = queue.some((item) => item.status === 'uploading');

    return (
        <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>{children}</DialogTrigger>
            <DialogContent className="bg-slate-900 text-slate-50 sm:max-w-md">
                <DialogHeader>
                    <DialogTitle>Upload Documents</DialogTitle>
                </DialogHeader>

                <div
                    {...getRootProps()}
                    className={`mt-4 rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
                        isDragActive
                            ? 'border-primary bg-primary/10'
                            : 'border-slate-800 bg-slate-950/50 hover:border-slate-700'
                    }`}
                >
                    <input {...getInputProps()} />
                    <div className="flex flex-col items-center gap-3">
                        <Upload className="h-6 w-6 text-slate-300" aria-hidden="true" />
                        <p className="text-sm font-medium text-slate-100">Click or drag files to upload</p>
                        <p className="text-xs text-slate-400">
                            PDF, DOCX, PPTX, XLSX, TXT (up to 10 MB)
                        </p>
                    </div>
                </div>

                {queue.length > 0 && (
                    <ul className="mt-4 max-h-[260px] space-y-2 overflow-y-auto pr-1" aria-label="Upload queue">
                        {queue.map((item, index) => (
                            <li
                                key={`${item.file.name}-${index}`}
                                className="rounded-md border border-slate-800 bg-slate-900 p-3"
                            >
                                <div className="flex items-start gap-3">
                                    <FileIcon className="mt-1 h-5 w-5 text-blue-400" aria-hidden="true" />
                                    <div className="min-w-0 flex-1">
                                        <p className="truncate text-sm text-slate-100">{item.file.name}</p>
                                        <p className="text-xs text-slate-400">
                                            {formatBytes(item.file.size)}
                                        </p>
                                        {(item.status === 'uploading' || item.status === 'queued') && (
                                            <Progress value={item.progress} className="mt-2 h-2" />
                                        )}
                                        {item.status === 'processing' && item.docStatus && (
                                            <div className="mt-2 flex items-center gap-2">
                                                <StatusBadge status={item.docStatus} />
                                                <span className="text-xs text-slate-400">Parsing and indexing</span>
                                            </div>
                                        )}
                                        {item.status === 'error' && (
                                            <p className="mt-2 flex items-center gap-1 text-xs text-red-300">
                                                <AlertCircle className="h-3 w-3" />
                                                {item.error}
                                            </p>
                                        )}
                                    </div>
                                    <Button
                                        variant="ghost"
                                        size="icon"
                                        aria-label={`Remove ${item.file.name}`}
                                        className="h-8 w-8 text-slate-400"
                                        disabled={item.status === 'uploading'}
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            setQueue((prev) => prev.filter((_, i) => i !== index));
                                        }}
                                    >
                                        <X className="h-4 w-4" />
                                    </Button>
                                </div>
                            </li>
                        ))}
                    </ul>
                )}

                <div className="mt-4 flex justify-end gap-2">
                    <Button
                        variant="outline"
                        onClick={() => setQueue([])}
                        disabled={isUploading || queue.length === 0}
                    >
                        Clear
                    </Button>
                    <Button onClick={() => void handleUpload()} disabled={queue.length === 0 || isUploading}>
                        {isUploading ? (
                            <>
                                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                                Uploading
                            </>
                        ) : (
                            'Upload Files'
                        )}
                    </Button>
                </div>

            </DialogContent>
        </Dialog>
    );
}
