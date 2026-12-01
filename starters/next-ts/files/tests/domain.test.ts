import test from 'node:test';
import assert from 'node:assert/strict';
import { message } from '../src/domain.js';
test('message trims a supplied name', () => assert.equal(message('  Ada  '), 'Hello, Ada!'));
test('message supplies a useful default', () => assert.equal(message('  '), 'Hello, developer!'));
