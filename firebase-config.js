// Public Firebase web app configuration for paulsnider.net.
// These values identify the Firebase project in the browser and are safe to commit
// once Email/Password, Google sign-in, and authorized domains (paulsnider.net)
// are configured in the Firebase console.
export const firebaseConfig = {
    apiKey: 'AIzaSyDXUUN6_AlkeMClxpJGV_O3Il8PVQ6IfvU',
    authDomain: 'paulsnider-net.firebaseapp.com',
    projectId: 'paulsnider-net',
    storageBucket: 'paulsnider-net.firebasestorage.app',
    messagingSenderId: '459729122540',
    appId: '1:459729122540:web:ed39aaf1ac795d3bbb61c9'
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
