import { createServer } from 'node:http';
import { message } from './domain.js';
export function createApp() { return createServer((request, response) => {
 response.setHeader('Content-Type', 'application/json; charset=utf-8');
 if (request.url === '/health') { response.end(JSON.stringify({status:'ok', ...(process.env.DELIVERY_SMOKE_TOKEN ? {smoke_token:process.env.DELIVERY_SMOKE_TOKEN} : {})})); }
 else if (request.url === '/api/message') { response.end(JSON.stringify({message:message('developer'), project:__PROJECT_NAME_JSON__})); }
 else { response.statusCode=404; response.end(JSON.stringify({error:'Not found'})); }
}); }
