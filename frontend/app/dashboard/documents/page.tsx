'use client';

import { FileText, Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { PageHeader } from '@/components/ui/page-header';
import { DocumentTable } from '@/components/documents/document-table';
import { UploadModal } from '@/components/documents/upload-modal';

export default function DocumentsPage() {
    return (
        <div className="space-y-6">
            <PageHeader
                icon={<FileText className="h-6 w-6" />}
                title="Documents"
                description="Manage and organize your knowledge base."
                actions={
                    <UploadModal>
                        <Button className="bg-gradient-to-r from-blue-600 to-cyan-600 shadow-lg shadow-blue-500/20 hover:from-blue-700 hover:to-cyan-700">
                            <Plus className="mr-2 h-4 w-4" />
                            Upload Document
                        </Button>
                    </UploadModal>
                }
            />

            <DocumentTable />
        </div>
    );
}
