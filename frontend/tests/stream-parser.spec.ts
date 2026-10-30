// Transport contract tests: feed the real parser fragmented HTTP response bytes.
import { test, expect } from '@playwright/test';
import { createServer } from 'node:http';
import { askStream } from '../src/lib/api';

async function withStream(parts: Buffer[], run: () => Promise<void>) {
  const server = createServer(async (_request, response) => {
    response.writeHead(200, { 'Content-Type': 'text/event-stream' });
    for (const part of parts) {
      response.write(part);
      await new Promise(resolve => setTimeout(resolve, 5));
    }
    response.end();
  });
  await new Promise<void>(resolve => server.listen(0, '127.0.0.1', resolve));
  const address = server.address() as { port: number };
  const fetch = globalThis.fetch;
  globalThis.fetch = (input, init) => fetch(new URL(String(input), `http://127.0.0.1:${address.port}`), init);
  try { await run(); }
  finally {
    globalThis.fetch = fetch;
    server.closeAllConnections();
    await new Promise<void>(resolve => server.close(() => resolve()));
  }
}

const body = { question: 'q', mode: 'engine' as const, budget: 2 };

test('SSE parser preserves split UTF-8, CRLF and combined frames', async () => {
  const text = 'event: answer_delta\r\ndata: {"system":"engine","text":"café"}\r\n\r\nevent: usage\ndata: {"system":"engine","total_tokens":12}\n\nevent: done\ndata: {"result":{"answer":"café"}}\n\n';
  const bytes = Buffer.from(text);
  const split = bytes.indexOf(Buffer.from('é')) + 1;
  await withStream([bytes.subarray(0, split), bytes.subarray(split, split + 7), bytes.subarray(split + 7)], async () => {
    const events: unknown[] = [];
    const result = await askStream(body, (event, data) => events.push([event, data]));
    expect(events).toEqual([
      ['answer_delta', { system: 'engine', text: 'café' }],
      ['usage', { system: 'engine', total_tokens: 12 }],
    ]);
    expect((result as any).result.answer).toBe('café');
  });
});

test('SSE parser rejects premature EOF instead of leaving a pending answer', async () => {
  await withStream([Buffer.from('event: stage\ndata: {"system":"engine","name":"Searching"}\n\n')], async () => {
    await expect(askStream(body, () => {})).rejects.toThrow('Connection closed');
  });
});

test('SSE parser surfaces terminal errors', async () => {
  await withStream([Buffer.from('event: error\ndata: {"error":"Temporarily unavailable"}\n\n')], async () => {
    await expect(askStream(body, () => {})).rejects.toThrow('Temporarily unavailable');
  });
});
