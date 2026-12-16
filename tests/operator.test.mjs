import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

test('operator edits survive refresh, stay per ticket and clear on decision', () => {
  const elements = new Map();
  const document = {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, { querySelectorAll: () => [] });
      return elements.get(id);
    }
  };
  const context = vm.createContext({
    document, setInterval() {}, fetch: () => new Promise(() => {})
  });
  vm.runInContext(readFileSync(new URL('../static/app.js', import.meta.url), 'utf8'), context);
  const show = (id, status = 'review') => {
    context.ticket = {id, status, sources: [], draft: 'original'};
    vm.runInContext('data=[ticket]; selected=ticket.id; detail()', context);
    return document.getElementById('reply');
  };
  const box = show(1);
  box.value = 'edited';
  box.oninput();
  assert.equal(show(1).value, 'edited');
  assert.equal(show(2).value, 'original');
  assert.equal(show(1).value, 'edited');
  box.value = '';
  box.oninput();
  assert.equal(show(1).value, '');
  show(1, 'rejected');
  assert.equal(show(1).value, 'original');
});
