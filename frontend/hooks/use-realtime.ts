'use client';

import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';

interface DocumentStatusEvent {
    doc_id: string;
    status: string;
    message?: string;
}

export function useDocumentStatusStream(
    orgId: string,
    docId?: string,
    enabled = true,
) {
    const queryClient = useQueryClient();

    useEffect(() => {
        if (!enabled || !orgId) {
            return;
        }

        const params = new URLSearchParams();
        if (docId) {
            params.set('doc_id', docId);
        }

        const url = `/api/proxy/organizations/${orgId}/events?${params.toString()}`;
        const eventSource = new EventSource(url, { withCredentials: true });

        eventSource.onmessage = (event) => {
            try {
                const payload = JSON.parse(event.data) as DocumentStatusEvent;
                queryClient.invalidateQueries({ queryKey: ['documents', orgId] });
                if (payload.doc_id) {
                    queryClient.invalidateQueries({
                        queryKey: ['document', orgId, payload.doc_id],
                    });
                }
            } catch {
                // ignore malformed events
            }
        };

        eventSource.onerror = () => {
            eventSource.close();
        };

        return () => {
            eventSource.close();
        };
    }, [docId, enabled, orgId, queryClient]);
}
