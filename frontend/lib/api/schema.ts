/**
 * OpenAPI path definitions.
 * Replace by running: npm run generate:api
 */
export interface paths {
    '/organizations/{org_id}/rag/answer/stream': {
        post: {
            parameters: { path: { org_id: string } };
            requestBody: { content: { 'application/json': { question: string } } };
            responses: { 200: { content: { 'text/event-stream': unknown } } };
        };
    };
    '/organizations/{org_id}/search': {
        post: {
            parameters: { path: { org_id: string } };
            requestBody: {
                content: {
                    'application/json': {
                        query: string;
                        mode?: string;
                        limit?: number;
                        include_chunk_text?: boolean;
                    };
                };
            };
            responses: { 200: { content: { 'application/json': unknown } } };
        };
    };
    '/auth/me': {
        get: { responses: { 200: { content: { 'application/json': unknown } } } };
    };
}
