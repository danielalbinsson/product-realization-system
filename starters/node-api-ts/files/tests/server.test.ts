import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createApp } from '../src/server.js';
test('API responds and rejects unknown routes', async () => {
 const app=createApp(); app.listen(0,'127.0.0.1'); await once(app,'listening');
 try { const address=app.address(); assert.ok(address && typeof address !== 'string');
 const origin=`http://127.0.0.1:${address.port}`;
 const response=await fetch(origin+'/api/message'); assert.equal(response.status,200); assert.equal((await response.json()).message,'Hello, developer!');
 assert.equal((await fetch(origin+'/missing')).status,404);
 } finally { app.closeAllConnections(); await new Promise<void>((resolve,reject) => app.close(error => error ? reject(error) : resolve())); }
});
