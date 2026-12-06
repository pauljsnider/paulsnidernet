import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { isFirebaseConfigured } from '../firebase-config.js';
import {
    extractUserDetails,
    formatAuthError,
    formatProviderName,
    getInitials,
    getSafePhotoUrl,
    shouldFallbackToRedirect
} from '../private-auth-helpers.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');

// Placeholder config detection
assert.equal(isFirebaseConfigured({
    apiKey: 'YOUR_FIREBASE_API_KEY',
    authDomain: 'YOUR_FIREBASE_PROJECT_ID.firebaseapp.com',
    projectId: 'YOUR_FIREBASE_PROJECT_ID',
    appId: 'YOUR_FIREBASE_APP_ID'
}), false);

assert.equal(isFirebaseConfigured({
    apiKey: 'AIzaSyExampleKey123456',
    authDomain: 'paulsnider-net.firebaseapp.com',
    projectId: 'paulsnider-net',
    appId: '1:123456789:web:abcdef123456'
}), true);

assert.equal(isFirebaseConfigured(null), false);
assert.equal(isFirebaseConfigured({ apiKey: 'AIzaSyOnlyOneKey' }), false);

// Provider formatting
assert.equal(formatProviderName('google.com'), 'Google');
assert.equal(formatProviderName('password'), 'Email & Password');
assert.equal(formatProviderName('github.com'), 'github.com');
assert.equal(formatProviderName(''), 'Unknown');

// Photo URL sanitization
assert.equal(
    getSafePhotoUrl('https://lh3.googleusercontent.com/a/example'),
    'https://lh3.googleusercontent.com/a/example'
);
assert.equal(getSafePhotoUrl('http://example.com/pic.png'), '');
assert.equal(getSafePhotoUrl('javascript:alert(1)'), '');
assert.equal(getSafePhotoUrl('not-a-url'), '');

// Initials
assert.equal(getInitials('Paul Snider', 'paul@paulsnider.net'), 'PS');
assert.equal(getInitials('Paul', 'paul@paulsnider.net'), 'PA');
assert.equal(getInitials('', 'paul@paulsnider.net'), 'P');
assert.equal(getInitials('', ''), '?');

// User detail extraction
const details = extractUserDetails({
    displayName: 'Paul Snider',
    email: 'paul@paulsnider.net',
    emailVerified: true,
    uid: 'uid-123',
    photoURL: 'https://lh3.googleusercontent.com/a/photo',
    providerData: [{ providerId: 'google.com' }, { providerId: 'password' }, { providerId: 'google.com' }],
    metadata: {
        creationTime: '2026-01-15T12:00:00Z',
        lastSignInTime: '2026-12-06T18:30:00Z'
    }
});
assert.equal(details.displayName, 'Paul Snider');
assert.equal(details.email, 'paul@paulsnider.net');
assert.equal(details.emailVerified, true);
assert.equal(details.uid, 'uid-123');
assert.deepEqual(details.providers, ['Google', 'Email & Password']);
assert.equal(details.photoURL, 'https://lh3.googleusercontent.com/a/photo');
assert.equal(details.initials, 'PS');
assert.notEqual(details.createdAt, 'Unavailable');
assert.notEqual(details.lastSignInAt, 'Unavailable');

// Error formatting & redirect fallback
assert.equal(formatAuthError({ code: 'auth/invalid-credential' }), 'Invalid email or password.');
assert.equal(formatAuthError({ code: 'auth/popup-closed-by-user' }), 'Google sign-in was cancelled.');
assert.equal(formatAuthError({ code: 'auth/unknown-code' }), 'Sign-in failed. Please try again.');
assert.equal(shouldFallbackToRedirect({ code: 'auth/popup-blocked' }), true);
assert.equal(shouldFallbackToRedirect({ code: 'auth/operation-not-supported-in-this-environment' }), true);
assert.equal(shouldFallbackToRedirect({ code: 'auth/popup-closed-by-user' }), false);

// Ensure private.html has no leftover demo credentials or deprecated gapi.auth2
const privateHtml = fs.readFileSync(path.join(repoRoot, 'private.html'), 'utf8');
assert.doesNotMatch(privateHtml, /username === 'demo'/);
assert.doesNotMatch(privateHtml, /gapi\.auth2/);
assert.match(privateHtml, /<script type="module" src="private-auth\.js"><\/script>/);

console.log('test_private_auth.mjs: all assertions passed');
