import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

const guide = readFileSync(new URL('../../docs/INTEGRATIONS.md', import.meta.url), 'utf8');
const example = guide.split('```js\n')[1].split('const endpoint =')[0];

for (const event of ['error', 'close']) {
  test(`the chat example keeps both recovery IDs on socket ${event}`, async () => {
    class WebSocket extends EventEmitter {
      constructor() {
        super();
        queueMicrotask(() => this.emit('open'));
      }

      send(data) {
        const { id } = JSON.parse(data);
        this.emit('message', JSON.stringify({ id, event: 'session_start', session_id: 's1' }));
        if (event === 'error') this.emit('error', new Error('connection reset'));
        this.emit('close');
      }
    }

    const source = example.replace(/^import .*$/gm, '').replace('export function', 'function');
    const chat = runInNewContext(source + '\nchat', { WebSocket, randomUUID: () => 'req' });
    await assert.rejects(chat({}, { profile: 'demo', text: 'hello' }), {
      sessionId: 's1',
      requestId: 'req',
      message: event === 'error' ? 'connection reset' : 'socket closed before done',
    });
  });
}

test('the chat example keeps an unsaved answer with its warning', async () => {
  class WebSocket extends EventEmitter {
    constructor() {
      super();
      queueMicrotask(() => this.emit('open'));
    }
    send() {
      for (const frame of [
        { event: 'reply', text: 'answer', session_id: 's1' },
        { event: 'error', code: 'save_failed', text: 'not saved' },
        { event: 'done' },
      ]) this.emit('message', JSON.stringify({ id: 'req', ...frame }));
    }
    close() {}
  }
  const source = example.replace(/^import .*$/gm, '').replace('export function', 'function');
  const chat = runInNewContext(source + '\nchat', { WebSocket, randomUUID: () => 'req' });
  const result = await chat({}, { profile: 'demo', text: 'hello' });
  assert.equal(result.text, 'answer');
  assert.equal(result.warning, 'not saved');
});
