'use client';

import { Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { DocumentTable } from '@/components/documents/document-table';
import { UploadModal } from '@/components/documents/upload-modal';

export default function DocumentsPage() {
    return (
        <div className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-bold text-white tracking-tight">Documents</h1>
                    <p className="text-slate-400">Manage and organize your knowledge base.</p>
                </div>
                <UploadModal>
                    <Button className="bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-700 hover:to-cyan-700 shadow-lg shadow-blue-500/20">
                        <Plus className="mr-2 h-4 w-4" />
                        Upload Document
                    </Button>
                </UploadModal>
            </div>

            <DocumentTable />
        </div>
    );
}
