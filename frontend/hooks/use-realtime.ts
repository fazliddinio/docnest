/**
 * Hook for real-time updates using Server-Sent Events.
 */

import { useEffect, useRef, useState } from 'react';

interface EventData {
  type: string;
  data: any;
}

export function useRealtimeUpdates(
  orgId: string,
  docId?: string,
  enabled: boolean = true
) {
  const [status, setStatus] = useState<'connecting' | 'connected' | 'disconnected' | 'error'>('disconnected');
  const [lastEvent, setLastEvent] = useState<EventData | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!enabled || !orgId) {
      return;
    }

    const token = localStorage.getItem('access_token');
    if (!token) {
      return;
    }

    // Build URL
    let url = `${process.env.NEXT_PUBLIC_API_URL}/organizations/${orgId}/events`;
    if (docId) {
      url += `?doc_id=${docId}`;
    }

    // Create EventSource
    const eventSource = new EventSource(url, {
      withCredentials: true,
    });

    eventSourceRef.current = eventSource;

    eventSource.onopen = () => {
      setStatus('connected');
    };

    eventSource.onmessage = (event) => {
      try {
        const data: EventData = JSON.parse(event.data);
        setLastEvent(data);

        // Handle document status updates
        if (data.type === 'document_status') {
          // Trigger re-fetch or update UI
          window.dispatchEvent(
            new CustomEvent('documentStatusUpdate', { detail: data.data })
          );
        }
      } catch (error) {
        console.error('Failed to parse SSE event:', error);
      }
    };

    eventSource.onerror = (error) => {
      console.error('SSE error:', error);
      setStatus('error');
      // Attempt to reconnect after delay
      setTimeout(() => {
        if (eventSource.readyState === EventSource.CLOSED) {
          setStatus('connecting');
        }
      }, 5000);
    };

    return () => {
      eventSource.close();
      eventSourceRef.current = null;
      setStatus('disconnected');
    };
  }, [orgId, docId, enabled]);

  return {
    status,
    lastEvent,
    reconnect: () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
      setStatus('connecting');
    },
  };
}

