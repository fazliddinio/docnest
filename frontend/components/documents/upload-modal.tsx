'use client';

import { useCallback, useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { Upload, X, File as FileIcon, Loader2 } from 'lucide-react';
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
import { useMutation, useQueryClient } from '@tanstack/react-query';
import apiClient from '@/lib/api-client';
import { useAuthStore } from '@/lib/store';

export function UploadModal({ children }: { children: React.ReactNode }) {
    const [open, setOpen] = useState(false);
    const [files, setFiles] = useState<File[]>([]);
    const { toast } = useToast();
    const queryClient = useQueryClient();
    const { currentOrg } = useAuthStore();

    const onDrop = useCallback((acceptedFiles: File[]) => {
        setFiles((prev) => [...prev, ...acceptedFiles]);
    }, []);

    const { getRootProps, getInputProps, isDragActive } = useDropzone({
        onDrop,
        maxSize: 10 * 1024 * 1024, // 10MB default
        accept: {
            'application/pdf': ['.pdf'],
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
            'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
            'text/plain': ['.txt'],
        },
    });

    const uploadMutation = useMutation({
        mutationFn: async (file: File) => {
            const formData = new FormData();
            formData.append('file', file);
            await apiClient.post(`/organizations/${currentOrg?.id}/documents`, formData, {
                headers: { 'Content-Type': 'multipart/form-data' },
            });
        },
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['documents', currentOrg?.id] });
            toast({
                title: 'Upload started',
                description: 'We are processing your documents.',
            });
        },
        onError: (error: any) => {
            toast({
                title: 'Upload failed',
                description: error.response?.data?.error?.message || 'Something went wrong',
                variant: 'destructive',
            });
        },
    });

    const handleUpload = async () => {
        if (!currentOrg) return;

        // Sequential upload for simplicity, can be parallel
        for (const file of files) {
            await uploadMutation.mutateAsync(file);
        }
        setFiles([]);
        setOpen(false);
    };

    return (
        <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
                {children}
            </DialogTrigger>
            <DialogContent className="sm:max-w-md bg-slate-900 border-slate-800 text-slate-50">
                <DialogHeader>
                    <DialogTitle>Upload Documents</DialogTitle>
                </DialogHeader>

                <div
                    {...getRootProps()}
                    className={`
                        mt-4 rounded-lg border-2 border-dashed p-8 text-center transition-colors
                        ${isDragActive
                            ? 'border-primary bg-primary/10'
                            : 'border-slate-800 hover:border-slate-700 bg-slate-950/50'}
                    `}
                >
                    <input {...getInputProps()} />
                    <div className="flex flex-col items-center gap-3">
                        <div className="h-12 w-12 rounded-full bg-slate-900 flex items-center justify-center border border-slate-800">
                            <Upload className="h-6 w-6 text-slate-400" />
                        </div>
                        <div className="space-y-1">
                            <p className="text-sm font-medium text-slate-200">
                                Click or drag files to upload
                            </p>
                            <p className="text-xs text-slate-500">
                                PDF, DOCX, PPTX, XLSX, TXT (up to 10MB)
                            </p>
                        </div>
                    </div>
                </div>

                {files.length > 0 && (
                    <div className="mt-4 space-y-2 max-h-[200px] overflow-y-auto pr-1">
                        {files.map((file, i) => (
                            <div key={i} className="flex items-center gap-3 p-2 rounded-md bg-slate-900 border border-slate-800">
                                <FileIcon className="h-8 w-8 text-blue-500/50 p-1.5 bg-blue-500/10 rounded-md" />
                                <div className="flex-1 min-w-0">
                                    <p className="text-sm text-slate-200 truncate">{file.name}</p>
                                    <p className="text-xs text-slate-500">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                                </div>
                                <Button
                                    variant="ghost"
                                    size="icon"
                                    className="h-8 w-8 text-slate-500 hover:text-red-400"
                                    onClick={(e) => {
                                        e.stopPropagation();
                                        setFiles(files.filter((_, idx) => idx !== i));
                                    }}
                                >
                                    <X className="h-4 w-4" />
                                </Button>
                            </div>
                        ))}
                    </div>
                )}

                <div className="mt-4 flex justify-end gap-2">
                    <Button variant="outline" onClick={() => setFiles([])} disabled={uploadMutation.isPending || files.length === 0}>
                        Clear
                    </Button>
                    <Button
                        onClick={handleUpload}
                        disabled={files.length === 0 || uploadMutation.isPending}
                        className={uploadMutation.isPending ? "w-32" : ""}
                    >
                        {uploadMutation.isPending ? (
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
