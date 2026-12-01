import { createApp } from './server.js';
const port = Number(process.argv[2] || 3000);
if (!Number.isInteger(port) || port < 0 || port > 65535) throw new Error('Port must be 0–65535');
const app = createApp();
app.listen(port, '127.0.0.1', () => { const address=app.address(); if (address && typeof address !== 'string') console.log(JSON.stringify({port:address.port})); });
