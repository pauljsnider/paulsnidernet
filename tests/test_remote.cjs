const assert = require('node:assert/strict');
const valid = require('../remote/scanner.js');
const base = 'https://arcade.paulsnider.net:51000/?room=';
const test = base + 'A'.repeat(32);
assert(valid(test));
assert(valid(base.replace('51000', '8793') + 'a'.repeat(36)));
for (const wrong of ['http://example.com/',test.replace('51000','8080'),test.replace('51000','66000'),test.replace('https:', 'http:'), test.replace('.net', '.net.example.org'),test.replace('/?', '/other?'), test + '&more=1', test + '#extra', test.slice(1), test + '\n', null]) assert.equal(valid(wrong), false);
console.log('Arcade invitation routing passed');
