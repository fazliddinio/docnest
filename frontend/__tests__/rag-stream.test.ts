import { TextDecoder, TextEncoder } from 'util';
import { streamRagAnswer } from '@/lib/rag-stream';

Object.assign(globalThis, { TextDecoder });

function respondWith(chunks: string[]) {
    const queue = chunks.map((chunk) => new TextEncoder().encode(chunk));
    const read = async () => {
        const value = queue.shift();
        return { done: value === undefined, value };
    };
    globalThis.fetch = jest.fn().mockResolvedValue({
        ok: true,
        headers: { get: () => null },
        body: { getReader: () => ({ read }) },
    });
}

const event = (data: object) => `data: ${JSON.stringify(data)}\n\n`;

const done = event({
    type: 'done',
    answer: 'Eighteen days. [doc:chunk]',
    citations: ['doc:chunk'],
    sources: [
        {
            chunk_id: 'chunk',
            doc_id: 'doc',
            filename: 'pto_policy.txt',
            page_number: 1,
            section_heading: 'PTO',
            snippet: 'Full-time employees accrue eighteen days per year.',
            score: 1,
        },
    ],
    model: 'no model',
});

describe('streamRagAnswer', () => {
    it('reads events that are split across network chunks', async () => {
        const stream = event({ type: 'token', content: 'Eighteen ' }) + event({ type: 'token', content: 'days.' }) + done;
        respondWith([stream.slice(0, 40), stream.slice(40, 95), stream.slice(95)]);
        const tokens: string[] = [];

        const result = await streamRagAnswer('org', { question: 'PTO?' }, { onToken: (token) => tokens.push(token) });

        expect(tokens.join('')).toBe('Eighteen days.');
        expect(result.metadata.model).toBe('no model');
    });

    it('shows the source passage, not text from the answer', async () => {
        respondWith([done]);

        const { citations } = await streamRagAnswer('org', { question: 'PTO?' }, { onToken: () => undefined });

        expect(citations[0].snippet).toBe('Full-time employees accrue eighteen days per year.');
        expect(citations[0].document.filename).toBe('pto_policy.txt');
    });

    it('reports an error sent by the server', async () => {
        respondWith([event({ type: 'error', detail: 'AI service is unavailable.' })]);

        await expect(streamRagAnswer('org', { question: 'PTO?' }, { onToken: () => undefined })).rejects.toThrow(
            'AI service is unavailable.',
        );
    });
});
