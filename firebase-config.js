// Public Firebase web app configuration for paulsnider.net.
// These values identify the Firebase project in the browser and are safe to commit
// once Email/Password, Google sign-in, and authorized domains (paulsnider.net)
// are configured in the Firebase console.
export const firebaseConfig = {
    apiKey: 'YOUR_FIREBASE_API_KEY',
    authDomain: 'YOUR_FIREBASE_PROJECT_ID.firebaseapp.com',
    projectId: 'YOUR_FIREBASE_PROJECT_ID',
    storageBucket: 'YOUR_FIREBASE_PROJECT_ID.firebasestorage.app',
    messagingSenderId: 'YOUR_FIREBASE_MESSAGING_SENDER_ID',
    appId: 'YOUR_FIREBASE_APP_ID'
};

const REQUIRED_KEYS = ['apiKey', 'authDomain', 'projectId', 'appId'];

export function isFirebaseConfigured(config = firebaseConfig) {
    if (!config || typeof config !== 'object') {
        return false;
    }
    return REQUIRED_KEYS.every((key) => {
        const value = config[key];
        return (
            typeof value === 'string' &&
            value.trim().length > 0 &&
            !value.includes('YOUR_FIREBASE_')
        );
    });
}
