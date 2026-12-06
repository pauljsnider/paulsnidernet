const PROVIDER_LABELS = {
    'google.com': 'Google',
    password: 'Email & Password'
};

const ERROR_MESSAGES = {
    'auth/invalid-credential': 'Invalid email or password.',
    'auth/wrong-password': 'Invalid email or password.',
    'auth/user-not-found': 'Invalid email or password.',
    'auth/invalid-email': 'Please enter a valid email address.',
    'auth/missing-password': 'Please enter your password.',
    'auth/user-disabled': 'This account has been disabled.',
    'auth/too-many-requests': 'Too many attempts. Please wait a moment and try again.',
    'auth/popup-closed-by-user': 'Google sign-in was cancelled.',
    'auth/cancelled-popup-request': 'Another sign-in window is already open.',
    'auth/unauthorized-domain': 'This domain is not authorized in Firebase Authentication yet.',
    'auth/operation-not-allowed': 'This sign-in method is not enabled in Firebase Authentication yet.',
    'auth/network-request-failed': 'Network error. Please check your connection and try again.'
};

const REDIRECT_FALLBACK_CODES = new Set([
    'auth/popup-blocked',
    'auth/operation-not-supported-in-this-environment'
]);

export function formatProviderName(providerId) {
    if (!providerId || typeof providerId !== 'string') {
        return 'Unknown';
    }
    return PROVIDER_LABELS[providerId] || providerId;
}

export function getSafePhotoUrl(photoURL) {
    if (!photoURL || typeof photoURL !== 'string') {
        return '';
    }
    try {
        const parsed = new URL(photoURL);
        if (parsed.protocol === 'https:') {
            return parsed.href;
        }
    } catch (_) {
        return '';
    }
    return '';
}

export function getInitials(displayName, email) {
    const cleanName = typeof displayName === 'string' ? displayName.trim() : '';
    if (cleanName) {
        const parts = cleanName.split(/\s+/).filter(Boolean);
        if (parts.length >= 2) {
            return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
        }
        return parts[0].slice(0, 2).toUpperCase();
    }
    const cleanEmail = typeof email === 'string' ? email.trim() : '';
    if (cleanEmail) {
        return cleanEmail[0].toUpperCase();
    }
    return '?';
}

export function formatTimestamp(value) {
    if (!value) {
        return 'Unavailable';
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
        return 'Unavailable';
    }
    return date.toLocaleString('en-US', {
        dateStyle: 'medium',
        timeStyle: 'short'
    });
}

export function extractUserDetails(user) {
    const email = user && typeof user.email === 'string' && user.email.trim()
        ? user.email.trim()
        : '';
    const rawName = user && typeof user.displayName === 'string' && user.displayName.trim()
        ? user.displayName.trim()
        : '';
    const providerData = Array.isArray(user && user.providerData) ? user.providerData : [];
    const providers = Array.from(
        new Set(
            providerData
                .map((item) => formatProviderName(item && item.providerId))
                .filter((label) => label !== 'Unknown')
        )
    );

    return {
        displayName: rawName || email || 'Signed-in User',
        email: email || 'Not provided',
        emailVerified: Boolean(user && user.emailVerified),
        uid: user && typeof user.uid === 'string' ? user.uid : '',
        providers: providers.length > 0 ? providers : ['Firebase'],
        photoURL: getSafePhotoUrl(user && user.photoURL),
        initials: getInitials(rawName, email),
        createdAt: formatTimestamp(user && user.metadata && user.metadata.creationTime),
        lastSignInAt: formatTimestamp(user && user.metadata && user.metadata.lastSignInTime)
    };
}

export function formatAuthError(error) {
    const code = error && typeof error.code === 'string' ? error.code : '';
    if (code && ERROR_MESSAGES[code]) {
        return ERROR_MESSAGES[code];
    }
    return 'Sign-in failed. Please try again.';
}

export function shouldFallbackToRedirect(error) {
    const code = error && typeof error.code === 'string' ? error.code : '';
    return REDIRECT_FALLBACK_CODES.has(code);
}
