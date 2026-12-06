import { firebaseConfig, isFirebaseConfigured } from './firebase-config.js';
import {
    extractUserDetails,
    formatAuthError,
    shouldFallbackToRedirect
} from './private-auth-helpers.js';

const FIREBASE_SDK_VERSION = '11.6.0';
const FIREBASE_APP_URL = `https://www.gstatic.com/firebasejs/${FIREBASE_SDK_VERSION}/firebase-app.js`;
const FIREBASE_AUTH_URL = `https://www.gstatic.com/firebasejs/${FIREBASE_SDK_VERSION}/firebase-auth.js`;

function getElements() {
    return {
        pageHeading: document.getElementById('pageHeading'),
        pageSubtitle: document.getElementById('pageSubtitle'),
        authLoading: document.getElementById('authLoading'),
        authSetupNotice: document.getElementById('authSetupNotice'),
        loginCard: document.getElementById('loginCard'),
        loginForm: document.getElementById('loginForm'),
        emailInput: document.getElementById('email'),
        passwordInput: document.getElementById('password'),
        signInBtn: document.getElementById('signInBtn'),
        resetPasswordBtn: document.getElementById('resetPasswordBtn'),
        googleLoginBtn: document.getElementById('googleLoginBtn'),
        loginMessage: document.getElementById('loginMessage'),
        accountCard: document.getElementById('accountCard'),
        accountAvatarImg: document.getElementById('accountAvatarImg'),
        accountAvatarFallback: document.getElementById('accountAvatarFallback'),
        accountName: document.getElementById('accountName'),
        accountEmail: document.getElementById('accountEmail'),
        accountVerifiedBadge: document.getElementById('accountVerifiedBadge'),
        detailEmail: document.getElementById('detailEmail'),
        detailProviders: document.getElementById('detailProviders'),
        detailUid: document.getElementById('detailUid'),
        detailCreated: document.getElementById('detailCreated'),
        detailLastSignIn: document.getElementById('detailLastSignIn'),
        logoutBtn: document.getElementById('logoutBtn'),
        accountMessage: document.getElementById('accountMessage')
    };
}

function setMessage(el, text, type = 'info') {
    if (!text) {
        el.textContent = '';
        el.className = 'auth-message';
        el.hidden = true;
        return;
    }
    el.textContent = text;
    el.className = `auth-message auth-message--${type}`;
    el.hidden = false;
}

function setView(els, view) {
    els.authLoading.hidden = view !== 'loading';
    els.loginCard.hidden = view !== 'signed-out';
    els.accountCard.hidden = view !== 'signed-in';

    if (view === 'signed-in') {
        els.pageHeading.textContent = 'Account Details';
        els.pageSubtitle.textContent = 'You are signed in to paulsnider.net.';
    } else {
        els.pageHeading.textContent = 'Sign In';
        els.pageSubtitle.textContent = 'Sign in with your email and password or with Google to view your account details.';
    }
}

function setBusy(els, busy) {
    els.signInBtn.disabled = busy;
    els.googleLoginBtn.disabled = busy;
    els.resetPasswordBtn.disabled = busy;
    els.emailInput.disabled = busy;
    els.passwordInput.disabled = busy;
    els.logoutBtn.disabled = busy;
}

function renderAccountDetails(els, user) {
    const details = extractUserDetails(user);

    els.accountName.textContent = details.displayName;
    els.accountEmail.textContent = details.email;
    els.accountVerifiedBadge.textContent = details.emailVerified ? 'Verified email' : 'Email not verified';
    els.accountVerifiedBadge.className = details.emailVerified
        ? 'status-badge status-badge--verified'
        : 'status-badge status-badge--unverified';

    els.detailEmail.textContent = details.email;
    els.detailProviders.textContent = details.providers.join(', ');
    els.detailUid.textContent = details.uid || 'Unavailable';
    els.detailCreated.textContent = details.createdAt;
    els.detailLastSignIn.textContent = details.lastSignInAt;

    els.accountAvatarFallback.textContent = details.initials;

    if (details.photoURL) {
        els.accountAvatarImg.onerror = () => {
            els.accountAvatarImg.hidden = true;
            els.accountAvatarFallback.hidden = false;
        };
        els.accountAvatarImg.src = details.photoURL;
        els.accountAvatarImg.alt = `${details.displayName} avatar`;
        els.accountAvatarImg.hidden = false;
        els.accountAvatarFallback.hidden = true;
    } else {
        els.accountAvatarImg.removeAttribute('src');
        els.accountAvatarImg.hidden = true;
        els.accountAvatarFallback.hidden = false;
    }
}

async function initAuthPage() {
    const els = getElements();

    if (!isFirebaseConfigured(firebaseConfig)) {
        setView(els, 'signed-out');
        els.authSetupNotice.hidden = false;
        setBusy(els, true);
        return;
    }

    setView(els, 'loading');

    let appMod;
    let authMod;
    try {
        [appMod, authMod] = await Promise.all([
            import(FIREBASE_APP_URL),
            import(FIREBASE_AUTH_URL)
        ]);
    } catch (_) {
        setView(els, 'signed-out');
        setMessage(els.loginMessage, 'Unable to load Firebase Authentication. Please refresh and try again.', 'error');
        return;
    }

    const app = appMod.initializeApp(firebaseConfig);
    const auth = authMod.getAuth(app);
    const googleProvider = new authMod.GoogleAuthProvider();
    googleProvider.setCustomParameters({ prompt: 'select_account' });

    try {
        await authMod.getRedirectResult(auth);
    } catch (error) {
        setMessage(els.loginMessage, formatAuthError(error), 'error');
    }

    authMod.onAuthStateChanged(auth, (user) => {
        setBusy(els, false);
        if (user) {
            setMessage(els.loginMessage, '');
            setMessage(els.accountMessage, '');
            renderAccountDetails(els, user);
            setView(els, 'signed-in');
        } else {
            els.passwordInput.value = '';
            setMessage(els.accountMessage, '');
            setView(els, 'signed-out');
        }
    });

    els.loginForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        const email = els.emailInput.value.trim();
        const password = els.passwordInput.value;

        if (!email || !password) {
            setMessage(els.loginMessage, 'Please enter both your email and password.', 'error');
            return;
        }

        setBusy(els, true);
        setMessage(els.loginMessage, 'Signing in...', 'info');

        try {
            await authMod.signInWithEmailAndPassword(auth, email, password);
        } catch (error) {
            setBusy(els, false);
            setMessage(els.loginMessage, formatAuthError(error), 'error');
        }
    });

    els.googleLoginBtn.addEventListener('click', async () => {
        setBusy(els, true);
        setMessage(els.loginMessage, 'Opening Google sign-in...', 'info');

        try {
            await authMod.signInWithPopup(auth, googleProvider);
        } catch (error) {
            if (shouldFallbackToRedirect(error)) {
                setMessage(els.loginMessage, 'Redirecting to Google sign-in...', 'info');
                try {
                    await authMod.signInWithRedirect(auth, googleProvider);
                    return;
                } catch (redirectError) {
                    setBusy(els, false);
                    setMessage(els.loginMessage, formatAuthError(redirectError), 'error');
                    return;
                }
            }
            setBusy(els, false);
            setMessage(els.loginMessage, formatAuthError(error), 'error');
        }
    });

    els.resetPasswordBtn.addEventListener('click', async () => {
        const email = els.emailInput.value.trim();
        if (!email) {
            setMessage(els.loginMessage, 'Enter your email address above, then click Forgot password.', 'info');
            els.emailInput.focus();
            return;
        }

        setBusy(els, true);
        setMessage(els.loginMessage, 'Sending password reset email...', 'info');

        try {
            await authMod.sendPasswordResetEmail(auth, email);
            setMessage(els.loginMessage, 'If an account exists for that email, a password reset link has been sent.', 'success');
        } catch (error) {
            setMessage(els.loginMessage, formatAuthError(error), 'error');
        } finally {
            setBusy(els, false);
        }
    });

    els.logoutBtn.addEventListener('click', async () => {
        setBusy(els, true);
        setMessage(els.accountMessage, '');
        try {
            await authMod.signOut(auth);
        } catch (error) {
            setBusy(els, false);
            setMessage(els.accountMessage, formatAuthError(error), 'error');
        }
    });
}

document.addEventListener('DOMContentLoaded', initAuthPage);
