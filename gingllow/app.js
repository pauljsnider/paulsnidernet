/* ==========================================================================
   Gingllow — 5th Grade Gingerbread Zillow (Firebase Auth, Firestore & OpenAI)
   - Anyone can browse, filter, view the Overland Trail Christmas map, and Vote
     (1 vote per house per browser).
   - Simple shared Teacher Login (same Firebase Auth as paulsnider.net) unlocks
     Add New House, Update House, Delete, Examples toggle, and OpenAI Key.
   ========================================================================== */

import { initializeApp } from "https://www.gstatic.com/firebasejs/11.6.0/firebase-app.js";
import {
  getAuth,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  GoogleAuthProvider,
  signInWithPopup,
  signInWithRedirect,
  getRedirectResult,
  signOut
} from "https://www.gstatic.com/firebasejs/11.6.0/firebase-auth.js";
import {
  getFirestore,
  collection,
  doc,
  getDoc,
  setDoc,
  deleteDoc,
  onSnapshot,
  runTransaction
} from "https://www.gstatic.com/firebasejs/11.6.0/firebase-firestore.js";
import {
  getStorage,
  ref as storageRef,
  uploadString,
  getDownloadURL
} from "https://www.gstatic.com/firebasejs/11.6.0/firebase-storage.js";
import { firebaseConfig } from "./firebase-config.js";

/* --------------------------------------------------------------------------
   Firebase Initialization
   -------------------------------------------------------------------------- */
const fbApp = initializeApp(firebaseConfig);
const auth = getAuth(fbApp);
const db = getFirestore(fbApp);
// Free Spark tier stores compressed JPEGs directly in Firestore (gingllow_photos).
// Flip to true if you later enable a Blaze Firebase Storage bucket.
const USE_FIREBASE_STORAGE = false;
const storage = USE_FIREBASE_STORAGE ? getStorage(fbApp) : null;
let storageBucketUnavailable = !USE_FIREBASE_STORAGE;

const TEACHERS = [
  "Miss Emily Moore",
  "Mrs. Hannah Saysoff",
  "Mrs. Regan LeValley",
  "Ms. AuBree Zuehl"
];

const TEACHER_ZONES = [
  {
    match: "Moore",
    shortName: "Miss Moore",
    neighborhood: "Peppermint Grove (NW)",
    color: "#C81E2B",
    slots: [
      { x: 22, y: 26 }, { x: 35, y: 27 }, { x: 28, y: 34 },
      { x: 18, y: 37 }, { x: 39, y: 37 }, { x: 24, y: 42 },
      { x: 35, y: 42 }, { x: 17, y: 28 }, { x: 31, y: 23 },
      { x: 42, y: 29 }, { x: 20, y: 44 }, { x: 38, y: 23 }
    ]
  },
  {
    match: "Saysoff",
    shortName: "Mrs. Saysoff",
    neighborhood: "Evergreen Heights (NE)",
    color: "#166534",
    slots: [
      { x: 64, y: 26 }, { x: 77, y: 27 }, { x: 70, y: 34 },
      { x: 60, y: 37 }, { x: 81, y: 37 }, { x: 66, y: 42 },
      { x: 77, y: 42 }, { x: 58, y: 28 }, { x: 72, y: 23 },
      { x: 83, y: 29 }, { x: 62, y: 44 }, { x: 80, y: 23 }
    ]
  },
  {
    match: "LeValley",
    shortName: "Mrs. LeValley",
    neighborhood: "Frosting Valley (SW)",
    color: "#006AFF",
    slots: [
      { x: 22, y: 65 }, { x: 35, y: 66 }, { x: 28, y: 73 },
      { x: 19, y: 77 }, { x: 38, y: 77 }, { x: 25, y: 81 },
      { x: 35, y: 82 }, { x: 18, y: 67 }, { x: 31, y: 62 },
      { x: 41, y: 70 }, { x: 21, y: 71 }, { x: 37, y: 62 }
    ]
  },
  {
    match: "Zuehl",
    shortName: "Ms. Zuehl",
    neighborhood: "Sugarplum Woods (SE)",
    color: "#7E22CE",
    slots: [
      { x: 64, y: 65 }, { x: 76, y: 66 }, { x: 69, y: 73 },
      { x: 60, y: 77 }, { x: 78, y: 76 }, { x: 66, y: 81 },
      { x: 74, y: 81 }, { x: 59, y: 67 }, { x: 71, y: 62 },
      { x: 80, y: 69 }, { x: 62, y: 71 }, { x: 77, y: 62 }
    ]
  }
];

const EXAMPLE_LISTINGS = [
  {
    id: "example-gumdrop-castle",
    isExample: true,
    studentName: "Leo M. (Example)",
    teacher: "Miss Emily Moore",
    address: "77 Gumdrop Castle Way, Overland Trail, KS",
    price: 1250000,
    beds: 6,
    baths: 4,
    sqin: 240,
    style: "Castle",
    votes: 12,
    description:
      "Commanding the crown of Peppermint Grove, 77 Gumdrop Castle Way is a 6-bedroom gingerbread fortress built for candy royalty. Twin sprinkle-dusted sugar-cone watchtowers flank glowing yellow Jolly Rancher stained-glass windows and a graham-cracker licorice drawbridge.",
    highlights: [
      "Tall sugar-cone watchtowers",
      "Glowing Jolly Rancher stained-glass windows",
      "Graham-cracker & licorice drawbridge",
      "48 hand-placed gumdrops on the roof"
    ],
    rawTranscript:
      "MY GINGERBREAD LISTING\nHouse: 77 Gumdrop Castle Way\nPrice: $1,250,000\nRooms: 6 beds, 4 baths\nMy gingerbread castle has huge sugar cone towers and real Jolly Rancher windows that glow when you shine a flashlight! It has a licorice drawbridge so dragons cant get in.",
    photos: ["examples/gumdrop-castle.jpg"],
    handwritingPhoto: "examples/handwriting-castle.jpg",
    createdAt: 1765150000000,
    updatedAt: 1765150000000
  },
  {
    id: "example-cocoa-aframe",
    isExample: true,
    studentName: "Avery P. (Example)",
    teacher: "Mrs. Hannah Saysoff",
    address: "19 Hot Cocoa Trail, Evergreen Heights, KS",
    price: 645000,
    beds: 3,
    baths: 2,
    sqin: 128,
    style: "A-Frame Cabin",
    votes: 9,
    description:
      "Tucked near Overland Trail Elementary, this steep-pitched A-frame ski cabin delivers cozy winter charm. Features chocolate-wafer roof tiles dusted in powdered sugar, candy-cane porch pillars, a pretzel-rod woodpile, and two cheerful marshmallow snowmen out front.",
    highlights: [
      "Chocolate-wafer snow roof",
      "Candy-cane porch pillars",
      "Two marshmallow snowmen in the front yard",
      "Pretzel-rod firewood stack"
    ],
    rawTranscript:
      "GINGLOW HOUSE SHEET\nAddress: 19 Hot Cocoa Trail\nPrice: $645,000\n3 beds, 2 baths\nWelcome to the coziest A-frame ski cabin! Made with chocolate wafer roof tiles, candy cane porch posts, and two marshmallow snowmen out front.",
    photos: ["examples/cocoa-aframe.jpg"],
    handwritingPhoto: "examples/handwriting-cabin.jpg",
    createdAt: 1765145000000,
    updatedAt: 1765145000000
  },
  {
    id: "example-peppermint-cottage",
    isExample: true,
    studentName: "Maya T. (Example)",
    teacher: "Mrs. Regan LeValley",
    address: "412 Peppermint Lane, Frosting Valley, KS",
    price: 685000,
    beds: 4,
    baths: 2,
    sqin: 144,
    style: "Cottage",
    votes: 8,
    description:
      "Classic two-story Frosting Valley cottage featuring rainbow gumdrop roof shingles, sculpted royal-icing icicles, a showstopping peppermint swirl chimney, and a crunchy pretzel-stick picket fence.",
    highlights: [
      "Peppermint swirl chimney",
      "Rainbow gumdrop roof shingles",
      "Pretzel-stick picket fence",
      "Crushed peppermint walkway"
    ],
    rawTranscript:
      "412 Peppermint Lane - $685,000 - 4 beds 2 baths. Cozy 2-story gingerbread cottage with a giant peppermint swirl chimney and 36 rainbow gumdrops on the roof.",
    photos: ["examples/peppermint-cottage.jpg"],
    handwritingPhoto: "",
    createdAt: 1765140000000,
    updatedAt: 1765140000000
  },
  {
    id: "example-sugarplum-mansion",
    isExample: true,
    studentName: "Chloe W. (Example)",
    teacher: "Ms. AuBree Zuehl",
    address: "800 Sugarplum Blvd, Sugarplum Woods, KS",
    price: 1490000,
    beds: 7,
    baths: 5,
    sqin: 288,
    style: "Mansion",
    votes: 14,
    description:
      "Sprawling two-wing gingerbread mansion with hand-set M&M mosaic walls, pastel frosting trim, a wafer-cookie balcony, and a sparkling blue-frosting swimming pool stocked with gummy bear swimmers.",
    highlights: [
      "Blue-frosting swimming pool",
      "Gummy bear swimmers",
      "Colorful M&M mosaic walls",
      "Wafer-cookie sunset balcony"
    ],
    rawTranscript:
      "800 Sugarplum Blvd! $1,490,000. 7 bedrooms, 5 bathrooms. Two whole wings, colorful M&M walls, a wafer cookie balcony, and a blue frosting pool with gummy bears swimming inside!",
    photos: ["examples/sugarplum-mansion.jpg"],
    handwritingPhoto: "",
    createdAt: 1765135000000,
    updatedAt: 1765135000000
  },
  {
    id: "example-frosting-treehouse",
    isExample: true,
    studentName: "Ethan M. (Example)",
    teacher: "Miss Emily Moore",
    address: "55 Pine Cone Hollow, Peppermint Grove, KS",
    price: 760000,
    beds: 3,
    baths: 2,
    sqin: 162,
    style: "Treehouse",
    votes: 7,
    description:
      "Elevated high above Peppermint Grove on thick pretzel-rod stilts, this whimsical gingerbread treehouse includes frosted sugar-cone evergreens, Skittles stepping stones, and a sour-belt rainbow slide.",
    highlights: [
      "Pretzel-rod stilts",
      "Sour-belt rainbow porch slide",
      "Sugar-cone evergreen forest",
      "Skittles stepping-stone path"
    ],
    rawTranscript:
      "55 Pine Cone Hollow - $760,000 - 3 beds 2 baths. Why walk down stairs when you can slide off the porch on a rainbow sour belt?! Elevated on pretzel stilts with sugar cone pine trees.",
    photos: ["examples/frosting-treehouse.jpg"],
    handwritingPhoto: "",
    createdAt: 1765132000000,
    updatedAt: 1765132000000
  },
  {
    id: "example-snickerdoodle-ranch",
    isExample: true,
    studentName: "Zoe K. (Example)",
    teacher: "Mrs. Hannah Saysoff",
    address: "210 Snickerdoodle Ct, Evergreen Heights, KS",
    price: 535000,
    beds: 3,
    baths: 2,
    sqin: 150,
    style: "Ranch",
    votes: 5,
    description:
      "Single-story gingerbread ranch right by Overland Trail Elementary featuring pastel Necco wafer roof scallops, a full-size chocolate-bar garage door, marshmallow chimney smoke, and a candy-corn garden bed.",
    highlights: [
      "Chocolate-bar garage door",
      "Pastel Necco wafer roof tiles",
      "Mini-marshmallow chimney puffs",
      "Candy-corn flower garden"
    ],
    rawTranscript:
      "210 Snickerdoodle Court. $535,000. 3 beds, 2 baths. One-story ranch with a chocolate bar garage door for your candy sled, Necco wafer roof tiles, and marshmallow chimney smoke.",
    photos: ["examples/snickerdoodle-ranch.jpg"],
    handwritingPhoto: "",
    createdAt: 1765130000000,
    updatedAt: 1765130000000
  }
];

/* --------------------------------------------------------------------------
   App State
   -------------------------------------------------------------------------- */
const photoCache = new Map();

function getOrCreateVoterId() {
  const key = "gingllow_voter_id_v1";
  try {
    let id = localStorage.getItem(key);
    if (!id) {
      id = "v-" + (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(36).slice(2) + Date.now().toString(36));
      localStorage.setItem(key, id);
    }
    return id;
  } catch (_) {
    return "v-" + Date.now().toString(36);
  }
}

function loadVotedSet() {
  try {
    const raw = localStorage.getItem("gingllow_voted_ids_v1");
    if (raw) return new Set(JSON.parse(raw));
  } catch (_) {}
  return new Set();
}

function saveVotedSet(set) {
  try {
    localStorage.setItem("gingllow_voted_ids_v1", JSON.stringify([...set]));
  } catch (_) {}
}

const state = {
  user: null,
  isAuthorized: false,
  userRole: "teacher", // "admin" | "teacher"
  userAdminName: "",
  authReady: false,
  teachers: [...TEACHERS],
  firestoreOpenAiKey: "",
  localServerHasKey: false,
  firestoreListings: [],
  listingsLoaded: false,
  examplesCleared: false,
  voterId: getOrCreateVoterId(),
  votedIds: loadVotedSet(),
  votingBusy: new Set(),
  filters: {
    search: "",
    teacher: "all",
    sort: "votes-desc"
  },
  activeDetailId: null,
  activePhotoIndex: 0,
  selectedMapPinId: null,
  mapZoom: 1,
  editor: {
    mode: "create",
    editingId: null,
    photos: [],
    handwritingPhoto: "",
    highlights: [],
    isScanning: false,
    assistTab: "paper",
    isRecording: false,
    mediaRecorder: null,
    audioChunks: [],
    dirty: false,
    confirmingDiscard: false,
    discardConfirmTimer: null,
    confirmingDelete: false,
    deleteConfirmTimer: null
  }
};

const el = {
  cardsGrid: document.getElementById("cardsGrid"),
  mapPins: document.getElementById("mapPins"),
  mapPopover: document.getElementById("mapPopover"),
  mapStage: document.getElementById("mapStage"),
  mapCanvas: document.getElementById("mapCanvas"),
  mapTeacherLegend: document.getElementById("mapTeacherLegend"),
  resultsCount: document.getElementById("resultsCount"),
  emptyState: document.getElementById("emptyState"),
  emptyTitle: document.getElementById("emptyTitle"),
  emptyMessage: document.getElementById("emptyMessage"),
  emptyAddHouseBtn: document.getElementById("emptyAddHouseBtn"),
  emptyLoginBtn: document.getElementById("emptyLoginBtn"),
  emptyLoadExamplesBtn: document.getElementById("emptyLoadExamplesBtn"),
  searchInput: document.getElementById("searchInput"),
  searchClearBtn: document.getElementById("searchClearBtn"),
  teacherFilter: document.getElementById("teacherFilter"),
  sortSelect: document.getElementById("sortSelect"),
  examplesToggleBtn: document.getElementById("examplesToggleBtn"),
  examplesBar: document.getElementById("examplesBar"),
  examplesBarText: document.getElementById("examplesBarText"),
  removeExamplesBtn: document.getElementById("removeExamplesBtn"),
  openAiKeyBtn: document.getElementById("openAiKeyBtn"),
  openAiKeyLabel: document.getElementById("openAiKeyLabel"),
  addHouseHeaderBtn: document.getElementById("addHouseHeaderBtn"),
  signOutBtn: document.getElementById("signOutBtn"),
  openLoginBtn: document.getElementById("openLoginBtn"),
  detailModalBackdrop: document.getElementById("detailModalBackdrop"),
  detailContent: document.getElementById("detailContent"),
  detailVoteBtn: document.getElementById("detailVoteBtn"),
  detailVoteIcon: document.getElementById("detailVoteIcon"),
  detailVoteLabel: document.getElementById("detailVoteLabel"),
  detailVoteCount: document.getElementById("detailVoteCount"),
  detailEditBtn: document.getElementById("detailEditBtn"),
  editorModalBackdrop: document.getElementById("editorModalBackdrop"),
  editorKicker: document.getElementById("editorKicker"),
  editorModalTitle: document.getElementById("editorModalTitle"),
  houseForm: document.getElementById("houseForm"),
  inputStudentName: document.getElementById("inputStudentName"),
  inputTeacher: document.getElementById("inputTeacher"),
  houseCameraInput: document.getElementById("houseCameraInput"),
  housePhotosInput: document.getElementById("housePhotosInput"),
  editorPhotosStrip: document.getElementById("editorPhotosStrip"),
  paperCameraInput: document.getElementById("paperCameraInput"),
  paperPhotoInput: document.getElementById("paperPhotoInput"),
  scanPaperBtn: document.getElementById("scanPaperBtn"),
  paperEmptyMsg: document.getElementById("paperEmptyMsg"),
  paperLoadedWrap: document.getElementById("paperLoadedWrap"),
  paperPreviewImg: document.getElementById("paperPreviewImg"),
  scanStatusMsg: document.getElementById("scanStatusMsg"),
  removePaperBtn: document.getElementById("removePaperBtn"),
  assistPaperPane: document.getElementById("assistPaperPane"),
  assistVoicePane: document.getElementById("assistVoicePane"),
  recordVoiceBtn: document.getElementById("recordVoiceBtn"),
  recordVoiceLabel: document.getElementById("recordVoiceLabel"),
  buildFromVoiceBtn: document.getElementById("buildFromVoiceBtn"),
  voiceStatusMsg: document.getElementById("voiceStatusMsg"),
  voiceDictationInput: document.getElementById("voiceDictationInput"),
  inputAddress: document.getElementById("inputAddress"),
  inputPrice: document.getElementById("inputPrice"),
  inputBeds: document.getElementById("inputBeds"),
  inputBaths: document.getElementById("inputBaths"),
  inputSqin: document.getElementById("inputSqin"),
  inputStyle: document.getElementById("inputStyle"),
  inputDescription: document.getElementById("inputDescription"),
  inputTranscript: document.getElementById("inputTranscript"),
  highlightsEditorList: document.getElementById("highlightsEditorList"),
  addHighlightBtn: document.getElementById("addHighlightBtn"),
  deleteHouseBtn: document.getElementById("deleteHouseBtn"),
  cancelEditorBtn: document.getElementById("cancelEditorBtn"),
  saveHouseBtn: document.getElementById("saveHouseBtn"),
  loginModalBackdrop: document.getElementById("loginModalBackdrop"),
  loginForm: document.getElementById("loginForm"),
  loginEmail: document.getElementById("loginEmail"),
  loginPassword: document.getElementById("loginPassword"),
  loginSubmitBtn: document.getElementById("loginSubmitBtn"),
  googleLoginBtn: document.getElementById("googleLoginBtn"),
  loginErrorMsg: document.getElementById("loginErrorMsg"),
  keyModalBackdrop: document.getElementById("keyModalBackdrop"),
  keyForm: document.getElementById("keyForm"),
  inputOpenAiKey: document.getElementById("inputOpenAiKey"),
  toast: document.getElementById("toast"),
  mobileViewToggle: document.getElementById("mobileViewToggle"),
  mobileToggleText: document.getElementById("mobileToggleText")
};

/* --------------------------------------------------------------------------
   Helpers
   -------------------------------------------------------------------------- */
function isSignedIn() {
  return Boolean(state.user && state.isAuthorized);
}

function isOwnerAdmin() {
  return isSignedIn() && state.userRole === "admin";
}

function getDefaultTeacherForCurrentUser() {
  if (state.userRole === "admin") return "";
  const rawName = String(state.userAdminName || "").toLowerCase();
  const email = String(state.user?.email || "").toLowerCase();
  const matched = state.teachers.find((t) => {
    const last = t.trim().split(/\s+/).pop().toLowerCase();
    return (rawName && rawName.includes(last)) || (email && email.includes(last));
  });
  return matched || "";
}

function hasAnyOpenAiKey() {
  return Boolean(state.firestoreOpenAiKey || state.localServerHasKey);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatPrice(num) {
  return "$" + (Number(num) || 0).toLocaleString("en-US");
}

function parsePriceInput(raw) {
  const cleaned = String(raw ?? "").replace(/[^0-9.]/g, "");
  const n = Number(cleaned);
  return Number.isFinite(n) && n >= 0 ? Math.round(n) : 0;
}

function formatShortPinPrice(num) {
  const n = Number(num) || 0;
  if (n >= 1000000000) return "$" + (n / 1000000000).toFixed(1).replace(/\.0$/, "") + "B";
  if (n >= 1000000) return "$" + (n / 1000000).toFixed(n % 1000000 === 0 ? 1 : 2).replace(/\.?0+$/, "") + "M";
  if (n >= 1000) return "$" + Math.round(n / 1000) + "K";
  return "$" + n;
}

function getTeacherZone(teacherName) {
  const name = String(teacherName || "").toLowerCase();
  const found = TEACHER_ZONES.find((z) => name.includes(z.match.toLowerCase()));
  if (found) return found;
  const idx = Math.max(0, state.teachers.indexOf(teacherName)) % TEACHER_ZONES.length;
  return TEACHER_ZONES[idx];
}

let toastTimer = null;
function showToast(msg) {
  el.toast.textContent = msg;
  el.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.hidden = true;
  }, 3600);
}

function fileToCompressedDataUrl(file, maxDim = 1100, quality = 0.78) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read image file."));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => resolve(String(reader.result));
      img.onload = () => {
        let { width, height } = img;
        const scale = Math.min(1, maxDim / Math.max(width, height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(width * scale));
        canvas.height = Math.max(1, Math.round(height * scale));
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        resolve(canvas.toDataURL("image/jpeg", quality));
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  });
}

/* --------------------------------------------------------------------------
   Photo Storage (Firebase Storage with Automatic Free-Tier Firestore Fallback)
   -------------------------------------------------------------------------- */
async function uploadPhoto(dataUrl, folderPrefix) {
  if (!dataUrl || !dataUrl.startsWith("data:image/")) {
    return dataUrl || "";
  }
  const photoId = `${folderPrefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

  // 1. Try Firebase Storage first if bucket is active
  if (!storageBucketUnavailable) {
    try {
      const fileRef = storageRef(storage, `gingllow/${photoId}.jpg`);
      await uploadString(fileRef, dataUrl, "data_url");
      const downloadUrl = await getDownloadURL(fileRef);
      return downloadUrl;
    } catch (err) {
      // Bucket not provisioned on Spark tier -> seamlessly fall back to Firestore photo doc
      storageBucketUnavailable = true;
    }
  }

  // 2. Store compressed JPEG in Firestore gingllow_photos collection (works 100% free on Spark!)
  await setDoc(doc(db, "gingllow_photos", photoId), {
    dataUrl,
    createdAt: Date.now()
  });
  photoCache.set(`fsphoto://${photoId}`, dataUrl);
  return `fsphoto://${photoId}`;
}

async function resolvePhotoUrl(refStr) {
  if (!refStr) return "";
  if (!refStr.startsWith("fsphoto://")) return refStr;
  if (photoCache.has(refStr)) return photoCache.get(refStr);
  const photoId = refStr.slice("fsphoto://".length);
  try {
    const snap = await getDoc(doc(db, "gingllow_photos", photoId));
    if (snap.exists()) {
      const url = snap.data().dataUrl || "";
      photoCache.set(refStr, url);
      return url;
    }
  } catch (_) {}
  return "";
}

function hydrateDeferredImages(rootEl) {
  rootEl.querySelectorAll("img[data-photo-ref]").forEach(async (img) => {
    const refStr = img.getAttribute("data-photo-ref");
    if (!refStr) return;
    const resolved = await resolvePhotoUrl(refStr);
    if (resolved && img.getAttribute("data-photo-ref") === refStr) {
      img.src = resolved;
    }
  });
}

function imgAttrFor(refStr) {
  if (!refStr) return "";
  if (refStr.startsWith("fsphoto://")) {
    const cached = photoCache.get(refStr);
    if (cached) return `src="${escapeHtml(cached)}"`;
    return `data-photo-ref="${escapeHtml(refStr)}" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="`;
  }
  return `src="${escapeHtml(refStr)}"`;
}

/* --------------------------------------------------------------------------
   Active Listings View (Firestore + Built-in Examples before first removal)
   -------------------------------------------------------------------------- */
function getAllListings() {
  if (state.firestoreListings.length > 0 || state.examplesCleared) {
    return state.firestoreListings;
  }
  // If Firestore has no houses yet and examples haven't been cleared, show preview examples
  return EXAMPLE_LISTINGS.map((ex) => ({
    ...ex,
    _previewOnly: true,
    votes: ex.votes + (state.votedIds.has(ex.id) ? 1 : 0)
  }));
}

function getFilteredListings() {
  const all = getAllListings();
  const q = state.filters.search.trim().toLowerCase();
  const teacher = state.filters.teacher;

  const list = all.filter((item) => {
    if (teacher !== "all" && item.teacher !== teacher) return false;
    if (q) {
      const hay = [
        item.studentName,
        item.teacher,
        item.address,
        item.style,
        item.description,
        item.rawTranscript,
        ...(item.highlights || [])
      ]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (state.filters.sort === "votes-desc") {
    list.sort((a, b) => (b.votes || 0) - (a.votes || 0) || (b.updatedAt || 0) - (a.updatedAt || 0));
  } else if (state.filters.sort === "price-desc") {
    list.sort((a, b) => (b.price || 0) - (a.price || 0));
  } else if (state.filters.sort === "price-asc") {
    list.sort((a, b) => (a.price || 0) - (b.price || 0));
  } else if (state.filters.sort === "name-asc") {
    list.sort((a, b) => String(a.studentName || "").localeCompare(String(b.studentName || "")));
  } else {
    list.sort((a, b) => (b.updatedAt || b.createdAt || 0) - (a.updatedAt || a.createdAt || 0));
  }
  return list;
}

/* --------------------------------------------------------------------------
   Public Voting (1 Vote per House per Browser — Zero Login Required!)
   -------------------------------------------------------------------------- */
async function toggleVote(houseId) {
  if (state.votingBusy.has(houseId)) return;
  const item = getAllListings().find((x) => x.id === houseId);
  if (!item) return;

  // Preview-only example before Firestore seeding
  if (item._previewOnly) {
    if (state.votedIds.has(houseId)) {
      state.votedIds.delete(houseId);
      showToast("Vote removed.");
    } else {
      state.votedIds.add(houseId);
      showToast("Voted for " + (item.studentName || "this house") + "! ❤️");
    }
    saveVotedSet(state.votedIds);
    renderAll();
    if (state.activeDetailId === houseId) updateDetailVoteButton();
    return;
  }

  state.votingBusy.add(houseId);
  try {
    const houseRef = doc(db, "gingllow_houses", houseId);
    const voteRef = doc(db, "gingllow_houses", houseId, "votes", state.voterId);

    const votedNow = await runTransaction(db, async (tx) => {
      const [houseSnap, voteSnap] = await Promise.all([tx.get(houseRef), tx.get(voteRef)]);
      if (!houseSnap.exists()) throw new Error("House no longer exists.");
      const currentVotes = Number(houseSnap.data().votes || 0);

      if (voteSnap.exists()) {
        tx.delete(voteRef);
        tx.update(houseRef, { votes: Math.max(0, currentVotes - 1) });
        return false;
      } else {
        tx.set(voteRef, { createdAt: Date.now() });
        tx.update(houseRef, { votes: currentVotes + 1 });
        return true;
      }
    });

    if (votedNow) {
      state.votedIds.add(houseId);
      showToast("Vote counted! ❤️");
    } else {
      state.votedIds.delete(houseId);
      showToast("Vote removed.");
    }
    saveVotedSet(state.votedIds);
    renderAll();
    if (state.activeDetailId === houseId) updateDetailVoteButton();
  } catch (err) {
    showToast(err.message || "Could not submit vote.");
  } finally {
    state.votingBusy.delete(houseId);
  }
}

/* --------------------------------------------------------------------------
   Auth UI & Permissions (Single Shared Teacher Login)
   -------------------------------------------------------------------------- */
function updateAuthUI() {
  const authed = isSignedIn();
  const admin = isOwnerAdmin();
  el.openLoginBtn.hidden = authed;
  el.addHouseHeaderBtn.hidden = !authed;
  // Only show OpenAI Key setup button to owner/admins (hides tech jargon & protects key from teachers)
  el.openAiKeyBtn.hidden = !admin;
  el.signOutBtn.hidden = !authed;
  el.emptyAddHouseBtn.hidden = !authed;
  el.emptyLoginBtn.hidden = authed;
  el.detailEditBtn.hidden = !authed;

  if (authed && state.user?.email) {
    el.signOutBtn.title = `Signed in as ${state.user.email}`;
  }

  updateKeyStatusPill();
  renderAll();
}

function updateKeyStatusPill() {
  const ready = hasAnyOpenAiKey();
  el.openAiKeyBtn.classList.toggle("connected", ready);
  el.openAiKeyBtn.classList.toggle("missing", !ready);
  el.openAiKeyLabel.textContent = ready ? "OpenAI Ready" : "Set OpenAI Key";
}

async function loadTeacherOpenAiKey() {
  if (!isSignedIn()) {
    state.firestoreOpenAiKey = "";
    updateKeyStatusPill();
    return;
  }
  try {
    const snap = await getDoc(doc(db, "gingllow_config", "openai"));
    state.firestoreOpenAiKey = snap.exists() ? String(snap.data().apiKey || "").trim() : "";
  } catch (_) {
    state.firestoreOpenAiKey = "";
  }
  updateKeyStatusPill();
}

async function checkLocalServerStatus() {
  const h = window.location.hostname;
  const isLocalHost = h === "localhost" || h === "127.0.0.1" || h.startsWith("192.168.") || h.startsWith("10.");
  if (!isLocalHost) return;
  try {
    const resp = await fetch("/api/status");
    if (!resp.ok) return;
    const data = await resp.json();
    state.localServerHasKey = Boolean(data.hasOpenAiKey);
    updateKeyStatusPill();
  } catch (_) {}
}

async function seedExamplesIfFirstTeacherLogin() {
  if (!isSignedIn()) return;
  if (state.firestoreListings.length > 0 || state.examplesCleared) return;
  try {
    const metaSnap = await getDoc(doc(db, "gingllow_meta", "settings"));
    if (metaSnap.exists() && metaSnap.data().examplesCleared) return;
    await Promise.all(
      EXAMPLE_LISTINGS.map((ex) => setDoc(doc(db, "gingllow_houses", ex.id), ex))
    );
    await setDoc(doc(db, "gingllow_meta", "settings"), { examplesCleared: false }, { merge: true });
  } catch (_) {}
}

/* --------------------------------------------------------------------------
   Render Main View (Cards + Christmas Overland Trail Map)
   -------------------------------------------------------------------------- */
function populateTeacherDropdowns() {
  const currentFilter = state.filters.teacher;
  el.teacherFilter.innerHTML =
    `<option value="all">All 5th Grade Teachers</option>` +
    state.teachers.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join("");
  el.teacherFilter.value = state.teachers.includes(currentFilter) ? currentFilter : "all";

  el.inputTeacher.innerHTML =
    `<option value="" disabled>Select 5th grade teacher...</option>` +
    state.teachers.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join("");
}

function renderAll() {
  const all = getAllListings();
  const filtered = getFilteredListings();
  const authed = isSignedIn();
  const exampleCount = all.filter((x) => x.isExample).length;

  el.searchClearBtn.hidden = !state.filters.search;
  el.teacherFilter.classList.toggle("active-filter", state.filters.teacher !== "all");
  el.resultsCount.textContent = state.listingsLoaded
    ? `${filtered.length} ${filtered.length === 1 ? "home" : "homes"}`
    : "Loading homes...";

  // Examples bar & toggle (only teachers can remove/show examples)
  if (exampleCount > 0) {
    el.examplesBar.hidden = false;
    el.examplesBarText.textContent = `Showing ${exampleCount} example ${
      exampleCount === 1 ? "house" : "houses"
    } to preview Gingllow.`;
    el.removeExamplesBtn.hidden = !authed;
    el.examplesToggleBtn.hidden = true;
  } else {
    el.examplesBar.hidden = true;
    el.examplesToggleBtn.hidden = !authed;
  }
  el.emptyLoadExamplesBtn.hidden = !authed || exampleCount > 0;

  if (filtered.length === 0) {
    el.cardsGrid.innerHTML = "";
    el.emptyState.hidden = false;
    if (all.length === 0) {
      el.emptyTitle.textContent = "No gingerbread houses listed yet";
      el.emptyMessage.textContent = authed
        ? "Click + Add New House to add the first 5th-grade gingerbread house!"
        : "Check back soon, or sign in with Teacher Login to add gingerbread houses.";
    } else {
      el.emptyTitle.textContent = "No houses match your search";
      el.emptyMessage.textContent = "Try clearing the search box or switching teachers.";
    }
  } else {
    el.emptyState.hidden = true;
    el.cardsGrid.innerHTML = filtered
      .map((item) => {
        const cover = item.photos?.[0] || "";
        const photoCount = item.photos?.length || 0;
        const voted = state.votedIds.has(item.id);
        const votes = Number(item.votes || 0);
        const zone = getTeacherZone(item.teacher);

        return `
          <article class="z-card" data-id="${escapeHtml(item.id)}">
            <div class="z-card-media">
              ${
                cover
                  ? `<img class="z-card-img" ${imgAttrFor(cover)} alt="${escapeHtml(item.address)}" loading="lazy" />`
                  : `<div class="z-card-no-photo">🏠 No photo added yet</div>`
              }
              <div class="z-card-top-badges">
                <div class="z-card-badge-group">
                  ${item.isExample ? `<span class="z-card-badge example">EXAMPLE</span>` : ""}
                  <span class="z-card-badge">${photoCount} ${photoCount === 1 ? "photo" : "photos"}${
          item.handwritingPhoto ? " · 📝 Paper" : ""
        }</span>
                </div>
                ${
                  authed
                    ? `<button type="button" class="z-card-edit-btn" data-edit-id="${escapeHtml(item.id)}">Update</button>`
                    : ""
                }
              </div>
            </div>
            <div class="z-card-body">
              <div class="z-card-price-row">
                <span class="z-card-price">${formatPrice(item.price)}</span>
                <button type="button" class="z-vote-btn ${voted ? "voted" : ""}" data-vote-id="${escapeHtml(
          item.id
        )}" aria-label="Vote for ${escapeHtml(item.studentName)}'s house">
                  <span>${voted ? "❤️" : "♡"}</span>
                  <span>${votes}</span>
                </button>
              </div>
              <div class="z-card-specs">
                <span><strong>${escapeHtml(item.beds)}</strong> bds</span>
                <span class="z-spec-div">|</span>
                <span><strong>${escapeHtml(item.baths)}</strong> ba</span>
                <span class="z-spec-div">|</span>
                <span><strong>${escapeHtml(item.sqin)}</strong> sq in</span>
                <span class="z-spec-div">-</span>
                <span>${escapeHtml(item.style || "Gingerbread Home")}</span>
              </div>
              <div class="z-card-address">${escapeHtml(item.address || "Overland Trail, KS")}</div>
              <div class="z-card-attribution">
                BY: ${escapeHtml(item.studentName || "5th Grader")} ·
                <span class="z-teacher-dot" style="background:${zone.color};vertical-align:middle;margin:0 3px;"></span>
                ${escapeHtml(item.teacher || "")}
              </div>
            </div>
          </article>
        `;
      })
      .join("");
    hydrateDeferredImages(el.cardsGrid);
  }

  // Map Pins grouped & color-coded by teacher neighborhood
  const teacherSlotCounts = {};
  el.mapPins.innerHTML = filtered
    .map((item) => {
      const zone = getTeacherZone(item.teacher);
      const key = zone.match;
      const slotIdx = teacherSlotCounts[key] || 0;
      teacherSlotCounts[key] = slotIdx + 1;
      const slot = zone.slots[slotIdx % zone.slots.length];
      const overflow = Math.floor(slotIdx / zone.slots.length);
      const x = Math.min(86, Math.max(14, slot.x + overflow * 2.5));
      const y = Math.min(85, Math.max(18, slot.y + overflow * 2.5));
      const selected = state.selectedMapPinId === item.id ? "selected" : "";
      return `
        <button
          type="button"
          class="z-map-pin ${selected}"
          data-pin-id="${escapeHtml(item.id)}"
          style="left: ${x}%; top: ${y}%; --pin-color: ${zone.color};"
          title="${escapeHtml(item.studentName)} · ${escapeHtml(item.teacher)}"
          aria-label="${escapeHtml(item.studentName)} (${escapeHtml(item.teacher)}) - ${formatPrice(item.price)}"
        >${formatShortPinPrice(item.price)}</button>
      `;
    })
    .join("");

  // Clickable Teacher Neighborhood Legend
  el.mapTeacherLegend.innerHTML =
    `<button type="button" class="z-legend-chip ${state.filters.teacher === "all" ? "active" : ""}" data-legend-teacher="all">🎄 All (${all.length})</button>` +
    state.teachers
      .map((teacher) => {
        const zone = getTeacherZone(teacher);
        const count = all.filter((x) => x.teacher === teacher).length;
        const active = state.filters.teacher === teacher ? "active" : "";
        return `
          <button type="button" class="z-legend-chip ${active}" data-legend-teacher="${escapeHtml(teacher)}" style="--chip-color:${zone.color};">
            <span class="z-teacher-dot" style="background:${zone.color};"></span>
            <span>${escapeHtml(zone.shortName)} (${count})</span>
          </button>
        `;
      })
      .join("");

  el.mapTeacherLegend.querySelectorAll("[data-legend-teacher]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const picked = btn.getAttribute("data-legend-teacher");
      state.filters.teacher = picked;
      el.teacherFilter.value = picked;
      renderAll();
    });
  });

  if (state.selectedMapPinId && !filtered.some((x) => x.id === state.selectedMapPinId)) {
    closeMapPopover();
  }

  bindCardAndPinEvents();
}

function bindCardAndPinEvents() {
  el.cardsGrid.querySelectorAll(".z-card").forEach((card) => {
    const id = card.getAttribute("data-id");
    card.addEventListener("mouseenter", () => {
      const pin = el.mapPins.querySelector(`[data-pin-id="${CSS.escape(id)}"]`);
      if (pin) pin.classList.add("highlighted");
    });
    card.addEventListener("mouseleave", () => {
      const pin = el.mapPins.querySelector(`[data-pin-id="${CSS.escape(id)}"]`);
      if (pin) pin.classList.remove("highlighted");
    });
    card.addEventListener("click", (e) => {
      if (e.target.closest("[data-edit-id]") || e.target.closest("[data-vote-id]")) return;
      openDetailModal(id);
    });
  });

  el.cardsGrid.querySelectorAll("[data-vote-id]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleVote(btn.getAttribute("data-vote-id"));
    });
  });

  el.cardsGrid.querySelectorAll("[data-edit-id]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      openEditorForEdit(btn.getAttribute("data-edit-id"));
    });
  });

  el.mapPins.querySelectorAll(".z-map-pin").forEach((pin) => {
    const id = pin.getAttribute("data-pin-id");
    pin.addEventListener("mouseenter", () => {
      const card = el.cardsGrid.querySelector(`[data-id="${CSS.escape(id)}"]`);
      if (card) card.classList.add("highlighted");
    });
    pin.addEventListener("mouseleave", () => {
      const card = el.cardsGrid.querySelector(`[data-id="${CSS.escape(id)}"]`);
      if (card) card.classList.remove("highlighted");
    });
    pin.addEventListener("click", (e) => {
      e.stopPropagation();
      showMapPopover(id);
    });
  });
}

function showMapPopover(id) {
  const item = getAllListings().find((x) => x.id === id);
  if (!item) return;
  state.selectedMapPinId = id;
  el.mapPins.querySelectorAll(".z-map-pin").forEach((p) => {
    p.classList.toggle("selected", p.getAttribute("data-pin-id") === id);
  });
  const cover = item.photos?.[0] || "";
  el.mapPopover.innerHTML = `
    ${cover ? `<img class="z-popover-img" ${imgAttrFor(cover)} alt="" />` : ""}
    <div class="z-popover-body">
      <button type="button" class="z-popover-close" id="closePopoverBtn">&times;</button>
      <div class="z-popover-price">${formatPrice(item.price)} · ❤️ ${item.votes || 0}</div>
      <div class="z-popover-specs"><strong>${item.beds}</strong> bds | <strong>${item.baths}</strong> ba | <strong>${item.sqin}</strong> sq in</div>
      <div class="z-popover-address">${escapeHtml(item.studentName)} · ${escapeHtml(item.teacher)}</div>
      <div class="z-popover-cta">Open Gingllow listing &rarr;</div>
    </div>
  `;
  hydrateDeferredImages(el.mapPopover);
  el.mapPopover.hidden = false;
  el.mapPopover.onclick = (e) => {
    if (e.target.closest("#closePopoverBtn")) {
      e.stopPropagation();
      closeMapPopover();
      return;
    }
    openDetailModal(id);
  };
}

function closeMapPopover() {
  state.selectedMapPinId = null;
  el.mapPopover.hidden = true;
  el.mapPins.querySelectorAll(".z-map-pin").forEach((p) => p.classList.remove("selected"));
}

/* --------------------------------------------------------------------------
   Modal 1: Home Details
   -------------------------------------------------------------------------- */
function updateDetailVoteButton() {
  const item = getAllListings().find((x) => x.id === state.activeDetailId);
  if (!item) return;
  const voted = state.votedIds.has(item.id);
  el.detailVoteBtn.classList.toggle("voted", voted);
  el.detailVoteIcon.textContent = voted ? "❤️" : "♡";
  el.detailVoteLabel.textContent = voted ? "Voted" : "Vote";
  el.detailVoteCount.textContent = String(item.votes || 0);
}

function openDetailModal(id) {
  const item = getAllListings().find((x) => x.id === id);
  if (!item) return;
  state.activeDetailId = id;
  state.activePhotoIndex = 0;
  el.detailEditBtn.hidden = !isSignedIn();
  updateDetailVoteButton();
  renderDetailModal(item);
  el.detailModalBackdrop.hidden = false;
  document.body.style.overflow = "hidden";
}

function renderDetailModal(item) {
  const photos = item.photos || [];
  const activePhoto = photos[state.activePhotoIndex] || "";
  const hasPaper = Boolean(item.handwritingPhoto);

  el.detailContent.innerHTML = `
    <div class="z-detail-gallery ${hasPaper ? "" : "single-col"}">
      <div class="z-gallery-main">
        ${
          activePhoto
            ? `<img ${imgAttrFor(activePhoto)} alt="${escapeHtml(item.address)}" />`
            : `<div class="z-card-no-photo">🏠 No house pictures uploaded yet</div>`
        }
        ${
          photos.length > 1
            ? `
              <button type="button" class="z-gallery-nav prev" id="galleryPrev" aria-label="Previous photo">&lsaquo;</button>
              <button type="button" class="z-gallery-nav next" id="galleryNext" aria-label="Next photo">&rsaquo;</button>
              <span class="z-gallery-counter">${state.activePhotoIndex + 1} / ${photos.length}</span>
            `
            : ""
        }
      </div>
      ${
        hasPaper
          ? `
            <div class="z-gallery-side">
              <div class="z-gallery-side-header">
                <span>📝 Scanned Handwritten Paper</span>
              </div>
              <div class="z-handwriting-sheet-wrap">
                <img ${imgAttrFor(item.handwritingPhoto)} alt="Handwritten description by ${escapeHtml(item.studentName)}" />
              </div>
            </div>
          `
          : ""
      }
    </div>

    ${
      photos.length > 1
        ? `
          <div class="z-detail-thumbs">
            ${photos
              .map(
                (src, idx) => `
                <button type="button" class="z-detail-thumb ${idx === state.activePhotoIndex ? "active" : ""}" data-thumb-idx="${idx}">
                  <img ${imgAttrFor(src)} alt="House photo ${idx + 1}" />
                </button>`
              )
              .join("")}
          </div>
        `
        : ""
    }

    <div class="z-detail-price-bar">
      <div class="z-detail-price">${formatPrice(item.price)}</div>
      <div class="z-detail-stats-big">
        <div class="z-stat-unit"><strong>${escapeHtml(item.beds)}</strong><span>beds</span></div>
        <div class="z-stat-unit"><strong>${escapeHtml(item.baths)}</strong><span>baths</span></div>
        <div class="z-stat-unit"><strong>${escapeHtml(item.sqin)}</strong><span>sq in</span></div>
      </div>
    </div>

    <h2 class="z-detail-address" id="detailAddressTitle">${escapeHtml(item.address || "Overland Trail, KS")}</h2>
    <div class="z-detail-byline">
      Built by <strong>${escapeHtml(item.studentName)}</strong> · Teacher: <strong>${escapeHtml(item.teacher)}</strong> · ${escapeHtml(item.style || "Gingerbread Home")}
    </div>

    ${
      (item.highlights || []).length
        ? `
          <div class="z-detail-section">
            <h3>What's Special</h3>
            <ul class="z-special-list">
              ${item.highlights.map((h) => `<li>${escapeHtml(h)}</li>`).join("")}
            </ul>
          </div>
        `
        : ""
    }

    <div class="z-detail-section">
      <div class="z-overview-header">
        <h3>Overview</h3>
        ${
          item.rawTranscript
            ? `
              <div class="z-segmented">
                <button type="button" class="z-seg-btn active" data-copy-mode="polished">✨ Gingllow Listing</button>
                <button type="button" class="z-seg-btn" data-copy-mode="raw">✏️ Kid's Exact Words</button>
              </div>
            `
            : ""
        }
      </div>
      <p class="z-overview-copy" id="detailOverviewCopy">${escapeHtml(item.description || item.rawTranscript || "No description added yet.")}</p>
    </div>
  `;

  hydrateDeferredImages(el.detailContent);

  const prev = document.getElementById("galleryPrev");
  const next = document.getElementById("galleryNext");
  if (prev) {
    prev.addEventListener("click", () => {
      state.activePhotoIndex = (state.activePhotoIndex - 1 + photos.length) % photos.length;
      renderDetailModal(item);
    });
  }
  if (next) {
    next.addEventListener("click", () => {
      state.activePhotoIndex = (state.activePhotoIndex + 1) % photos.length;
      renderDetailModal(item);
    });
  }
  el.detailContent.querySelectorAll("[data-thumb-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activePhotoIndex = Number(btn.getAttribute("data-thumb-idx"));
      renderDetailModal(item);
    });
  });

  const copyEl = document.getElementById("detailOverviewCopy");
  el.detailContent.querySelectorAll("[data-copy-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      el.detailContent.querySelectorAll("[data-copy-mode]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const isRaw = btn.getAttribute("data-copy-mode") === "raw";
      copyEl.textContent = isRaw ? item.rawTranscript : item.description;
      copyEl.classList.toggle("handwriting-mode", isRaw);
    });
  });
}

function closeDetailModal() {
  el.detailModalBackdrop.hidden = true;
  state.activeDetailId = null;
  document.body.style.overflow = "";
}

/* --------------------------------------------------------------------------
   Modal 2: Add / Update House (Signed-In Teachers Only)
   -------------------------------------------------------------------------- */
function requireTeacherAuth() {
  if (isSignedIn()) return true;
  openLoginModal();
  showToast("Please sign in with Teacher Login to add or update houses.");
  return false;
}

function resetDeleteConfirm() {
  clearTimeout(state.editor.deleteConfirmTimer);
  state.editor.confirmingDelete = false;
  state.editor.deleteConfirmTimer = null;
  el.deleteHouseBtn.textContent = "Delete House";
  el.deleteHouseBtn.classList.remove("confirming");
  el.deleteHouseBtn.disabled = false;
}

function resetDiscardConfirm() {
  clearTimeout(state.editor.discardConfirmTimer);
  state.editor.confirmingDiscard = false;
  state.editor.discardConfirmTimer = null;
  el.cancelEditorBtn.textContent = "Cancel";
  el.cancelEditorBtn.classList.remove("confirming-discard");
}

function markEditorDirty() {
  state.editor.dirty = true;
  if (state.editor.confirmingDiscard) resetDiscardConfirm();
}

function requestCloseEditorModal() {
  if (!state.editor.dirty) {
    closeEditorModal();
    return;
  }
  if (!state.editor.confirmingDiscard) {
    state.editor.confirmingDiscard = true;
    el.cancelEditorBtn.textContent = "Discard Changes?";
    el.cancelEditorBtn.classList.add("confirming-discard");
    clearTimeout(state.editor.discardConfirmTimer);
    state.editor.discardConfirmTimer = setTimeout(resetDiscardConfirm, 5000);
    showToast("Unsaved changes — tap 'Discard Changes?' to close without saving.");
    return;
  }
  closeEditorModal();
}

function openEditorForCreate() {
  if (!requireTeacherAuth()) return;
  stopActiveRecording(false);
  resetDeleteConfirm();
  resetDiscardConfirm();
  state.editor = {
    mode: "create",
    editingId: null,
    photos: [],
    handwritingPhoto: "",
    highlights: [""],
    isScanning: false,
    assistTab: "paper",
    isRecording: false,
    mediaRecorder: null,
    audioChunks: [],
    dirty: false,
    confirmingDiscard: false,
    discardConfirmTimer: null,
    confirmingDelete: false,
    deleteConfirmTimer: null
  };
  el.editorKicker.textContent = "ADD NEW HOUSE";
  el.editorModalTitle.textContent = "Add a New Gingerbread House";
  el.saveHouseBtn.textContent = "Publish House";
  el.deleteHouseBtn.hidden = true;

  el.inputStudentName.value = "";
  el.inputTeacher.value = getDefaultTeacherForCurrentUser();
  el.inputAddress.value = "";
  el.inputPrice.value = "";
  el.inputBeds.value = 3;
  el.inputBaths.value = 2;
  el.inputSqin.value = 144;
  el.inputStyle.value = "Gingerbread Cottage";
  el.inputDescription.value = "";
  el.inputTranscript.value = "";
  el.voiceDictationInput.value = "";

  setAssistTab("paper");
  setScanStatus("Ready to scan with OpenAI.", "");
  setVoiceStatus("Tap Record Voice to speak, or tap the box below and use your phone keyboard's 🎙️ mic, then tap Build Listing from Voice.", "");
  renderEditorPhotos();
  renderEditorPaper();
  renderHighlightsEditor();

  el.editorModalBackdrop.hidden = false;
  document.body.style.overflow = "hidden";
  el.inputStudentName.focus();
}

function openEditorForEdit(id) {
  if (!requireTeacherAuth()) return;
  const item = getAllListings().find((x) => x.id === id);
  if (!item) return;

  closeDetailModal();
  stopActiveRecording(false);
  resetDeleteConfirm();
  resetDiscardConfirm();

  state.editor = {
    mode: "edit",
    editingId: item.id,
    photos: [...(item.photos || [])],
    handwritingPhoto: item.handwritingPhoto || "",
    highlights: (item.highlights || []).length ? [...item.highlights] : [""],
    isScanning: false,
    assistTab: "paper",
    isRecording: false,
    mediaRecorder: null,
    audioChunks: [],
    dirty: false,
    confirmingDiscard: false,
    discardConfirmTimer: null,
    confirmingDelete: false,
    deleteConfirmTimer: null
  };

  if (item.teacher && !state.teachers.includes(item.teacher)) {
    state.teachers.push(item.teacher);
    populateTeacherDropdowns();
  }

  el.editorKicker.textContent = "UPDATE HOUSE";
  el.editorModalTitle.textContent = `Update ${item.studentName || "Gingerbread"}'s House`;
  el.saveHouseBtn.textContent = "Save Changes";
  el.deleteHouseBtn.hidden = false;

  el.inputStudentName.value = item.studentName || "";
  el.inputTeacher.value = item.teacher || "";
  el.inputAddress.value = item.address || "";
  el.inputPrice.value = item.price != null ? String(item.price) : "";
  el.inputBeds.value = item.beds ?? 3;
  el.inputBaths.value = item.baths ?? 2;
  el.inputSqin.value = item.sqin ?? 144;
  el.inputStyle.value = item.style || "Gingerbread Home";
  el.inputDescription.value = item.description || "";
  el.inputTranscript.value = item.rawTranscript || "";
  el.voiceDictationInput.value = "";

  setAssistTab("paper");
  setScanStatus(
    state.editor.handwritingPhoto
      ? "Paper attached. Upload a new photo or tap Scan Paper to re-read."
      : "Upload a scanned paper photo anytime.",
    ""
  );
  setVoiceStatus("Tap Record Voice to speak, or tap the box below and use your phone keyboard's 🎙️ mic, then tap Build Listing from Voice.", "");
  renderEditorPhotos();
  renderEditorPaper();
  renderHighlightsEditor();

  el.editorModalBackdrop.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeEditorModal() {
  stopActiveRecording(false);
  resetDeleteConfirm();
  resetDiscardConfirm();
  state.editor.dirty = false;
  el.editorModalBackdrop.hidden = true;
  document.body.style.overflow = "";
}

function setAssistTab(tab) {
  state.editor.assistTab = tab;
  el.assistPaperPane.hidden = tab !== "paper";
  el.assistVoicePane.hidden = tab !== "voice";
  document.querySelectorAll("[data-assist-tab]").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-assist-tab") === tab);
  });
}

function setScanStatus(text, tone) {
  el.scanStatusMsg.textContent = text;
  el.scanStatusMsg.className = "z-scan-msg" + (tone ? " " + tone : "");
}

function setVoiceStatus(text, tone) {
  el.voiceStatusMsg.textContent = text;
  el.voiceStatusMsg.className = "z-scan-msg" + (tone ? " " + tone : "");
}

function renderEditorPhotos() {
  if (state.editor.photos.length === 0) {
    el.editorPhotosStrip.innerHTML = `<div class="z-photo-empty">No house pictures yet. Tap <strong>Take Photo</strong> or <strong>Choose Photos</strong>.</div>`;
    return;
  }

  el.editorPhotosStrip.innerHTML = state.editor.photos
    .map(
      (src, idx) => `
      <div class="z-photo-tile ${idx === 0 ? "cover" : ""}">
        <img ${imgAttrFor(src)} alt="House photo ${idx + 1}" />
        ${
          idx === 0
            ? `<span class="z-photo-cover-tag">COVER</span>`
            : `<button type="button" class="z-photo-make-cover" data-cover-idx="${idx}">Make Cover</button>`
        }
        <button type="button" class="z-photo-remove" data-remove-photo="${idx}" aria-label="Remove photo">&times;</button>
      </div>`
    )
    .join("");

  hydrateDeferredImages(el.editorPhotosStrip);

  el.editorPhotosStrip.querySelectorAll("[data-remove-photo]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.editor.photos.splice(Number(btn.getAttribute("data-remove-photo")), 1);
      markEditorDirty();
      renderEditorPhotos();
    });
  });

  el.editorPhotosStrip.querySelectorAll("[data-cover-idx]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.getAttribute("data-cover-idx"));
      const [picked] = state.editor.photos.splice(idx, 1);
      state.editor.photos.unshift(picked);
      markEditorDirty();
      renderEditorPhotos();
    });
  });
}

async function renderEditorPaper() {
  const hasPaper = Boolean(state.editor.handwritingPhoto);
  el.paperEmptyMsg.hidden = hasPaper;
  el.paperLoadedWrap.hidden = !hasPaper;
  el.scanPaperBtn.disabled = !hasPaper || state.editor.isScanning;
  if (hasPaper) {
    const resolved = await resolvePhotoUrl(state.editor.handwritingPhoto);
    el.paperPreviewImg.src = resolved || state.editor.handwritingPhoto;
  }
}

function renderHighlightsEditor() {
  if (!state.editor.highlights.length) state.editor.highlights = [""];
  el.highlightsEditorList.innerHTML = state.editor.highlights
    .map(
      (val, idx) => `
      <div class="z-highlight-row">
        <input type="text" data-hl-idx="${idx}" value="${escapeHtml(val)}" placeholder="e.g., Peppermint chimney, Gumdrop roof, Jolly Rancher windows..." />
        <button type="button" class="z-highlight-del" data-hl-del="${idx}" aria-label="Remove item">&times;</button>
      </div>`
    )
    .join("");

  el.highlightsEditorList.querySelectorAll("[data-hl-idx]").forEach((input) => {
    input.addEventListener("input", () => {
      state.editor.highlights[Number(input.getAttribute("data-hl-idx"))] = input.value;
      markEditorDirty();
    });
  });

  el.highlightsEditorList.querySelectorAll("[data-hl-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.editor.highlights.splice(Number(btn.getAttribute("data-hl-del")), 1);
      markEditorDirty();
      renderHighlightsEditor();
    });
  });
}

function isPlaceholderStudentName(name) {
  const n = String(name || "").trim().toLowerCase();
  if (!n) return true;
  return [
    "unknown",
    "n/a",
    "na",
    "none",
    "null",
    "student",
    "anonymous",
    "unnamed",
    "not specified",
    "not provided",
    "5th grader",
    "fifth grader",
    "kid"
  ].includes(n);
}

function applyOpenAiListingResult(scanned) {
  if (!el.inputStudentName.value.trim() && !isPlaceholderStudentName(scanned.studentName)) {
    el.inputStudentName.value = String(scanned.studentName).trim();
  }
  if (scanned.address) el.inputAddress.value = scanned.address;
  if (scanned.price != null && Number(scanned.price) >= 0) el.inputPrice.value = String(Math.round(Number(scanned.price)));
  if (scanned.beds != null && Number(scanned.beds) >= 0) el.inputBeds.value = Math.round(Number(scanned.beds));
  if (scanned.baths != null && Number(scanned.baths) >= 0) el.inputBaths.value = Math.round(Number(scanned.baths));
  if (scanned.sqin != null && Number(scanned.sqin) >= 0) el.inputSqin.value = Math.round(Number(scanned.sqin));
  if (scanned.style) el.inputStyle.value = scanned.style;
  if (scanned.description) el.inputDescription.value = scanned.description;
  if (scanned.rawTranscript) el.inputTranscript.value = scanned.rawTranscript;
  if (Array.isArray(scanned.highlights) && scanned.highlights.length) {
    state.editor.highlights = [...scanned.highlights];
    renderHighlightsEditor();
  }
  markEditorDirty();
}

/* --------------------------------------------------------------------------
   OpenAI Calls (Direct using Teacher's Firestore Key, or Local Server Fallback)
   -------------------------------------------------------------------------- */
async function callOpenAiDirectChat(messages) {
  const resp = await fetch("https://api.openai.com/v1/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${state.firestoreOpenAiKey}`
    },
    body: JSON.stringify({
      model: "gpt-4o",
      response_format: { type: "json_object" },
      max_tokens: 900,
      messages
    })
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error?.message || `OpenAI API error (${resp.status})`);
  }
  return JSON.parse(data.choices[0].message.content);
}

async function callOpenAiDirectWhisper(audioBlob) {
  const form = new FormData();
  form.append("model", "whisper-1");
  form.append("file", audioBlob, "dictation.webm");
  const resp = await fetch("https://api.openai.com/v1/audio/transcriptions", {
    method: "POST",
    headers: { Authorization: `Bearer ${state.firestoreOpenAiKey}` },
    body: form
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.error?.message || `OpenAI Whisper error (${resp.status})`);
  }
  return String(data.text || "").trim();
}

async function scanPaperWithOpenAI() {
  if (!state.editor.handwritingPhoto || state.editor.isScanning) return;
  if (!hasAnyOpenAiKey()) {
    openKeyModal();
    showToast("Set your OpenAI API key first to scan handwriting.");
    return;
  }

  let imagePayload = await resolvePhotoUrl(state.editor.handwritingPhoto);
  if (!imagePayload.startsWith("data:image/")) {
    try {
      const resp = await fetch(imagePayload);
      const blob = await resp.blob();
      imagePayload = await fileToCompressedDataUrl(blob, 1500, 0.85);
    } catch (_) {
      setScanStatus("Could not load existing paper image. Re-upload it to scan.", "error");
      return;
    }
  }

  state.editor.isScanning = true;
  el.scanPaperBtn.disabled = true;
  el.scanPaperBtn.textContent = "Scanning with OpenAI...";
  setScanStatus("Reading handwriting with OpenAI Vision...", "");

  try {
    let listing;
    if (state.firestoreOpenAiKey) {
      const systemPrompt =
        "You are Gingllow, a playful Zillow-style real estate assistant for 5th-grade gingerbread houses. " +
        "Read the student's handwritten paper carefully and return ONLY valid JSON with keys: " +
        "address (string), price (non-negative integer), beds (non-negative integer), baths (non-negative integer), sqin (non-negative integer), style (string), " +
        "studentName (string — empty string '' if no name is written, NEVER write 'Unknown'), highlights (array of 3-7 short strings), rawTranscript (string), description (2-4 sentence Zillow-style listing).";
      listing = await callOpenAiDirectChat([
        { role: "system", content: systemPrompt },
        {
          role: "user",
          content: [
            {
              type: "text",
              text: `Read this 5th grader's handwritten sheet. Context: student='${el.inputStudentName.value.trim()}', teacher='${el.inputTeacher.value}'.`
            },
            { type: "image_url", image_url: { url: imagePayload, detail: "high" } }
          ]
        }
      ]);
    } else {
      const resp = await fetch("/api/scan-handwriting", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image: imagePayload,
          studentName: el.inputStudentName.value.trim(),
          teacher: el.inputTeacher.value
        })
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || "OpenAI scan failed.");
      listing = data.listing;
    }

    applyOpenAiListingResult(listing || {});
    setScanStatus("✓ Handwriting scanned! Review or tweak anything below.", "ok");
    showToast("OpenAI turned the handwritten paper into a Gingllow listing!");
  } catch (err) {
    setScanStatus(err.message || "Scan failed.", "error");
    showToast(err.message || "OpenAI scan failed.");
  } finally {
    state.editor.isScanning = false;
    el.scanPaperBtn.textContent = "✨ Scan Paper with OpenAI";
    renderEditorPaper();
  }
}

function stopActiveRecording(shouldSubmit) {
  const rec = state.editor.mediaRecorder;
  if (rec && rec.state !== "inactive") {
    rec._shouldSubmit = Boolean(shouldSubmit);
    rec.stop();
  }
  state.editor.isRecording = false;
  el.recordVoiceBtn.classList.remove("recording");
  el.recordVoiceLabel.textContent = "Record Voice";
}

async function toggleVoiceRecording() {
  if (state.editor.isRecording) {
    stopActiveRecording(true);
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
    setVoiceStatus(
      "Direct mic recording needs HTTPS or localhost — tap the text box below and use your phone keyboard's 🎙️ microphone, then tap Build Listing from Voice!",
      ""
    );
    el.voiceDictationInput.focus();
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    state.editor.mediaRecorder = recorder;
    state.editor.audioChunks = [];
    state.editor.isRecording = true;

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) state.editor.audioChunks.push(ev.data);
    };

    recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      const chunks = state.editor.audioChunks;
      state.editor.mediaRecorder = null;
      if (!recorder._shouldSubmit || !chunks.length) return;
      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      sendVoiceToOpenAI({ audioBlob: blob });
    };

    recorder.start();
    el.recordVoiceBtn.classList.add("recording");
    el.recordVoiceLabel.textContent = "Stop & Build Listing";
    setVoiceStatus("Listening... describe your gingerbread house, price, rooms & candy!", "");
  } catch (_) {
    setVoiceStatus(
      "Mic permission wasn't granted (browsers block mic on plain HTTP Wi-Fi). Tap the text box below and use your phone keyboard's 🎙️ mic, then tap Build Listing from Voice!",
      ""
    );
    el.voiceDictationInput.focus();
  }
}

async function sendVoiceToOpenAI({ audioBlob, transcript }) {
  if (state.editor.isScanning) return;
  if (!hasAnyOpenAiKey()) {
    openKeyModal();
    showToast("Set your OpenAI API key first to use Voice Dictation.");
    return;
  }

  state.editor.isScanning = true;
  el.buildFromVoiceBtn.disabled = true;
  el.recordVoiceBtn.disabled = true;
  el.buildFromVoiceBtn.textContent = "Building Listing...";
  setVoiceStatus(
    audioBlob ? "Transcribing voice with OpenAI Whisper & building listing..." : "Turning your voice notes into a Gingllow listing...",
    ""
  );

  try {
    let listing;
    let finalTranscript = transcript || "";

    if (state.firestoreOpenAiKey) {
      if (audioBlob) {
        finalTranscript = await callOpenAiDirectWhisper(audioBlob);
        if (!finalTranscript) throw new Error("No speech detected. Try speaking a bit closer to the mic.");
      }
      const systemPrompt =
        "You are Gingllow, a playful Zillow-style real estate assistant for 5th-grade gingerbread houses. " +
        "Turn the student's dictated description into ONLY valid JSON with keys: " +
        "address (string), price (non-negative integer), beds (non-negative integer), baths (non-negative integer), sqin (non-negative integer), style (string), " +
        "studentName (string — empty string '' if no name was spoken, NEVER write 'Unknown'), highlights (array of 3-7 short strings based strictly on what they said), rawTranscript (string), description (2-4 sentence Zillow-style listing).";
      listing = await callOpenAiDirectChat([
        { role: "system", content: systemPrompt },
        {
          role: "user",
          content: `Student dictation:\n${finalTranscript}\n\nContext: student='${el.inputStudentName.value.trim()}', teacher='${el.inputTeacher.value}'.`
        }
      ]);
      if (!listing.rawTranscript) listing.rawTranscript = finalTranscript;
    } else {
      let audioDataUrl = "";
      if (audioBlob) {
        audioDataUrl = await new Promise((resolve) => {
          const r = new FileReader();
          r.onload = () => resolve(String(r.result));
          r.readAsDataURL(audioBlob);
        });
      }
      const resp = await fetch("/api/dictate-listing", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          audio: audioDataUrl,
          transcript: finalTranscript,
          studentName: el.inputStudentName.value.trim(),
          teacher: el.inputTeacher.value
        })
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || "Voice dictation failed.");
      listing = data.listing;
      finalTranscript = data.transcript || finalTranscript;
    }

    if (finalTranscript) el.voiceDictationInput.value = finalTranscript;
    applyOpenAiListingResult(listing || {});
    setVoiceStatus("✓ Voice turned into a Gingllow listing! Review or tweak anything below.", "ok");
    showToast("OpenAI built the listing from your voice!");
  } catch (err) {
    setVoiceStatus(err.message || "Voice dictation failed.", "error");
    showToast(err.message || "Voice dictation failed.");
  } finally {
    state.editor.isScanning = false;
    el.buildFromVoiceBtn.disabled = false;
    el.recordVoiceBtn.disabled = false;
    el.buildFromVoiceBtn.textContent = "✨ Build Listing from Voice";
  }
}

/* --------------------------------------------------------------------------
   Save / Delete House & Examples (Firestore)
   -------------------------------------------------------------------------- */
async function submitHouseForm(e) {
  e.preventDefault();
  if (!requireTeacherAuth()) return;

  const studentName = el.inputStudentName.value.trim();
  if (!studentName) {
    showToast("Please enter the student's name.");
    el.inputStudentName.focus();
    return;
  }

  const teacher = el.inputTeacher.value.trim();
  if (!teacher) {
    showToast("Please select a 5th grade teacher.");
    el.inputTeacher.focus();
    return;
  }

  const rawPriceStr = el.inputPrice.value.trim();
  if (rawPriceStr.startsWith("-")) {
    showToast("Asking price can't be negative — enter $0 or more.");
    el.inputPrice.focus();
    return;
  }

  const bedsVal = Math.max(0, Math.round(Number(el.inputBeds.value) || 0));
  const bathsVal = Math.max(0, Math.round(Number(el.inputBaths.value) || 0));
  const sqinVal = Math.max(0, Math.round(Number(el.inputSqin.value) || 0));

  el.saveHouseBtn.disabled = true;
  const origLabel = el.saveHouseBtn.textContent;
  el.saveHouseBtn.textContent = "Saving...";

  try {
    const isEdit = state.editor.mode === "edit" && Boolean(state.editor.editingId);
    const existing = isEdit ? getAllListings().find((x) => x.id === state.editor.editingId) : null;
    const houseId = isEdit ? state.editor.editingId : `ging-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;

    // Upload any new data-URL photos
    const uploadedPhotos = [];
    for (const p of state.editor.photos) {
      const savedRef = await uploadPhoto(p, `house-${houseId}`);
      if (savedRef) uploadedPhotos.push(savedRef);
    }

    const savedPaper = state.editor.handwritingPhoto
      ? await uploadPhoto(state.editor.handwritingPhoto, `paper-${houseId}`)
      : "";

    const now = Date.now();
    const record = {
      id: houseId,
      isExample: existing ? Boolean(existing.isExample) : false,
      studentName,
      teacher,
      address: el.inputAddress.value.trim() || `${studentName}'s Gingerbread House`,
      price: parsePriceInput(rawPriceStr),
      beds: bedsVal,
      baths: bathsVal,
      sqin: sqinVal,
      style: el.inputStyle.value.trim() || "Gingerbread Home",
      description: el.inputDescription.value.trim(),
      highlights: state.editor.highlights.map((x) => x.trim()).filter(Boolean),
      rawTranscript: el.inputTranscript.value.trim(),
      photos: uploadedPhotos,
      handwritingPhoto: savedPaper,
      votes: existing ? Number(existing.votes || 0) : 0,
      createdAt: existing?.createdAt || now,
      updatedAt: now
    };

    await setDoc(doc(db, "gingllow_houses", houseId), record);

    closeEditorModal();
    showToast(isEdit ? "House updated!" : "New house published to Gingllow!");
    setTimeout(() => openDetailModal(houseId), 200);
  } catch (err) {
    showToast(err.message || "Could not save house.");
  } finally {
    el.saveHouseBtn.disabled = false;
    el.saveHouseBtn.textContent = origLabel;
  }
}

async function deleteCurrentHouse() {
  if (!requireTeacherAuth()) return;
  if (state.editor.mode !== "edit" || !state.editor.editingId) return;

  // In-page two-step confirmation (works in every mobile webview & automated browser — no window.confirm)
  if (!state.editor.confirmingDelete) {
    state.editor.confirmingDelete = true;
    el.deleteHouseBtn.textContent = "Confirm Delete";
    el.deleteHouseBtn.classList.add("confirming");
    clearTimeout(state.editor.deleteConfirmTimer);
    state.editor.deleteConfirmTimer = setTimeout(resetDeleteConfirm, 6000);
    return;
  }

  clearTimeout(state.editor.deleteConfirmTimer);
  el.deleteHouseBtn.disabled = true;
  el.deleteHouseBtn.textContent = "Deleting...";

  try {
    const existing = getAllListings().find((x) => x.id === state.editor.editingId);
    const photoRefs = [
      ...(existing?.photos || []),
      ...(existing?.handwritingPhoto ? [existing.handwritingPhoto] : [])
    ].filter((r) => typeof r === "string" && r.startsWith("fsphoto://"));

    await deleteDoc(doc(db, "gingllow_houses", state.editor.editingId));
    await Promise.allSettled(
      photoRefs.map((refStr) => deleteDoc(doc(db, "gingllow_photos", refStr.slice("fsphoto://".length))))
    );
    closeEditorModal();
    showToast("House removed.");
  } catch (err) {
    resetDeleteConfirm();
    showToast(err.message || "Could not delete house.");
  }
}

async function clearExampleHouses() {
  if (!requireTeacherAuth()) return;
  try {
    const exampleDocs = state.firestoreListings.filter((x) => x.isExample);
    await Promise.all(exampleDocs.map((x) => deleteDoc(doc(db, "gingllow_houses", x.id))));
    await setDoc(doc(db, "gingllow_meta", "settings"), { examplesCleared: true }, { merge: true });
    showToast("Example houses removed! Real student houses are untouched.");
  } catch (err) {
    showToast(err.message || "Could not remove examples.");
  }
}

async function loadExampleHouses() {
  if (!requireTeacherAuth()) return;
  try {
    const existingIds = new Set(state.firestoreListings.map((x) => x.id));
    const toAdd = EXAMPLE_LISTINGS.filter((ex) => !existingIds.has(ex.id));
    await Promise.all(toAdd.map((ex) => setDoc(doc(db, "gingllow_houses", ex.id), ex)));
    await setDoc(doc(db, "gingllow_meta", "settings"), { examplesCleared: false }, { merge: true });
    showToast("Example gingerbread houses loaded!");
  } catch (err) {
    showToast(err.message || "Could not load examples.");
  }
}

/* --------------------------------------------------------------------------
   Modal 3: Teacher Login (Same Simple Firebase Auth as paulsnider.net)
   -------------------------------------------------------------------------- */
function openLoginModal() {
  el.loginErrorMsg.hidden = true;
  el.loginErrorMsg.textContent = "";
  el.loginPassword.value = "";
  el.loginModalBackdrop.hidden = false;
  el.loginEmail.focus();
}

function closeLoginModal() {
  el.loginModalBackdrop.hidden = true;
}

function formatFirebaseAuthError(err) {
  const code = err?.code || "";
  if (code === "auth/invalid-credential" || code === "auth/wrong-password" || code === "auth/user-not-found") {
    return "Invalid email or password.";
  }
  if (code === "auth/unauthorized-domain") {
    return "Google Sign-In requires paulsnider.net or localhost. Use Email & Password when testing on a LAN IP.";
  }
  if (code === "auth/popup-closed-by-user") {
    return "Sign-in was canceled.";
  }
  return err?.message || "Sign-in failed.";
}

async function handleEmailLogin(e) {
  e.preventDefault();
  el.loginErrorMsg.hidden = true;
  el.loginSubmitBtn.disabled = true;
  try {
    await signInWithEmailAndPassword(auth, el.loginEmail.value.trim(), el.loginPassword.value);
    closeLoginModal();
    showToast("Signed in! You can now add and update houses.");
  } catch (err) {
    el.loginErrorMsg.textContent = formatFirebaseAuthError(err);
    el.loginErrorMsg.hidden = false;
  } finally {
    el.loginSubmitBtn.disabled = false;
  }
}

async function handleGoogleLogin() {
  el.loginErrorMsg.hidden = true;
  el.googleLoginBtn.disabled = true;
  const provider = new GoogleAuthProvider();
  try {
    await signInWithPopup(auth, provider);
    closeLoginModal();
    showToast("Signed in with Google! You can now add and update houses.");
  } catch (err) {
    if (err?.code === "auth/popup-blocked") {
      await signInWithRedirect(auth, provider);
      return;
    }
    el.loginErrorMsg.textContent = formatFirebaseAuthError(err);
    el.loginErrorMsg.hidden = false;
  } finally {
    el.googleLoginBtn.disabled = false;
  }
}

/* --------------------------------------------------------------------------
   Modal 4: OpenAI Key (Stored in Auth-Protected Firestore + Local Fallback)
   -------------------------------------------------------------------------- */
function openKeyModal() {
  if (!isOwnerAdmin()) {
    showToast("Only site admins can change the OpenAI API key.");
    return;
  }
  el.inputOpenAiKey.value = "";
  el.keyModalBackdrop.hidden = false;
  el.inputOpenAiKey.focus();
}

function closeKeyModal() {
  el.keyModalBackdrop.hidden = true;
}

async function submitOpenAiKey(e) {
  e.preventDefault();
  if (!requireTeacherAuth()) return;
  const apiKey = el.inputOpenAiKey.value.trim();
  if (!apiKey.startsWith("sk-")) {
    showToast("Please enter a valid OpenAI API key starting with 'sk-'.");
    return;
  }
  try {
    await setDoc(doc(db, "gingllow_config", "openai"), {
      apiKey,
      updatedAt: Date.now()
    });
    state.firestoreOpenAiKey = apiKey;

    // Also sync to local server if running locally
    try {
      await fetch("/api/config/openai-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ apiKey })
      });
      state.localServerHasKey = true;
    } catch (_) {}

    updateKeyStatusPill();
    closeKeyModal();
    showToast("OpenAI key saved securely for signed-in teachers!");
  } catch (err) {
    showToast(err.message || "Could not save OpenAI key.");
  }
}

/* --------------------------------------------------------------------------
   Event Wiring & Firestore Real-Time Listeners
   -------------------------------------------------------------------------- */
function bindEvents() {
  document.getElementById("logoReset").addEventListener("click", (e) => {
    e.preventDefault();
    state.filters.search = "";
    state.filters.teacher = "all";
    el.searchInput.value = "";
    el.teacherFilter.value = "all";
    renderAll();
  });

  el.addHouseHeaderBtn.addEventListener("click", openEditorForCreate);
  el.emptyAddHouseBtn.addEventListener("click", openEditorForCreate);
  el.openLoginBtn.addEventListener("click", openLoginModal);
  el.emptyLoginBtn.addEventListener("click", openLoginModal);
  el.signOutBtn.addEventListener("click", async () => {
    await signOut(auth);
    showToast("Signed out.");
  });

  el.removeExamplesBtn.addEventListener("click", clearExampleHouses);
  el.examplesToggleBtn.addEventListener("click", loadExampleHouses);
  el.emptyLoadExamplesBtn.addEventListener("click", loadExampleHouses);

  el.searchInput.addEventListener("input", () => {
    state.filters.search = el.searchInput.value;
    renderAll();
  });
  el.searchClearBtn.addEventListener("click", () => {
    state.filters.search = "";
    el.searchInput.value = "";
    renderAll();
  });
  el.teacherFilter.addEventListener("change", () => {
    state.filters.teacher = el.teacherFilter.value;
    renderAll();
  });
  el.sortSelect.addEventListener("change", () => {
    state.filters.sort = el.sortSelect.value;
    renderAll();
  });

  // Map Controls
  document.getElementById("mapZoomIn").addEventListener("click", () => {
    state.mapZoom = Math.min(1.6, Number((state.mapZoom + 0.18).toFixed(2)));
    el.mapStage.style.transform = `scale(${state.mapZoom})`;
  });
  document.getElementById("mapZoomOut").addEventListener("click", () => {
    state.mapZoom = Math.max(1, Number((state.mapZoom - 0.18).toFixed(2)));
    el.mapStage.style.transform = `scale(${state.mapZoom})`;
  });
  document.getElementById("mapResetBtn").addEventListener("click", () => {
    state.mapZoom = 1;
    el.mapStage.style.transform = "scale(1)";
    closeMapPopover();
  });
  el.mapCanvas.addEventListener("click", (e) => {
    if (!e.target.closest(".z-map-pin") && !e.target.closest(".z-map-popover")) {
      closeMapPopover();
    }
  });

  function setMobileView(view) {
    const showingMap = view === "map";
    document.body.classList.toggle("mobile-map-active", showingMap);
    el.mobileToggleText.textContent = showingMap ? "📋 List View" : "🎄 Map View";
    document.querySelectorAll("[data-mobile-view]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-mobile-view") === view);
    });
  }

  el.mobileViewToggle.addEventListener("click", () => {
    const isMap = document.body.classList.contains("mobile-map-active");
    setMobileView(isMap ? "list" : "map");
  });

  document.querySelectorAll("[data-mobile-view]").forEach((btn) => {
    btn.addEventListener("click", () => setMobileView(btn.getAttribute("data-mobile-view")));
  });

  // Detail Modal
  document.getElementById("closeDetailBtn").addEventListener("click", closeDetailModal);
  el.detailModalBackdrop.addEventListener("click", (e) => {
    if (e.target === el.detailModalBackdrop) closeDetailModal();
  });
  el.detailVoteBtn.addEventListener("click", () => {
    if (state.activeDetailId) toggleVote(state.activeDetailId);
  });
  el.detailEditBtn.addEventListener("click", () => {
    if (state.activeDetailId) openEditorForEdit(state.activeDetailId);
  });

  // Editor Modal (guards unsaved work against accidental Cancel / backdrop misclick)
  document.getElementById("closeEditorBtn").addEventListener("click", requestCloseEditorModal);
  el.cancelEditorBtn.addEventListener("click", requestCloseEditorModal);
  el.editorModalBackdrop.addEventListener("click", (e) => {
    if (e.target === el.editorModalBackdrop) requestCloseEditorModal();
  });

  [
    el.inputStudentName,
    el.inputTeacher,
    el.inputAddress,
    el.inputPrice,
    el.inputBeds,
    el.inputBaths,
    el.inputSqin,
    el.inputStyle,
    el.inputDescription,
    el.inputTranscript
  ].forEach((field) => {
    field.addEventListener("input", markEditorDirty);
    field.addEventListener("change", markEditorDirty);
  });

  async function handleHouseFiles(inputEl) {
    const files = Array.from(inputEl.files || []);
    for (const file of files) {
      if (!file.type.startsWith("image/")) continue;
      const dataUrl = await fileToCompressedDataUrl(file);
      state.editor.photos.push(dataUrl);
      markEditorDirty();
    }
    inputEl.value = "";
    renderEditorPhotos();
  }

  async function handlePaperFile(inputEl) {
    const file = inputEl.files?.[0];
    if (!file || !file.type.startsWith("image/")) return;
    const dataUrl = await fileToCompressedDataUrl(file, 1400, 0.82);
    state.editor.handwritingPhoto = dataUrl;
    markEditorDirty();
    inputEl.value = "";
    setScanStatus("Paper loaded! Tap 'Scan Paper with OpenAI' to fill in the listing.", "");
    renderEditorPaper();
  }

  el.houseCameraInput.addEventListener("change", () => handleHouseFiles(el.houseCameraInput));
  el.housePhotosInput.addEventListener("change", () => handleHouseFiles(el.housePhotosInput));
  el.paperCameraInput.addEventListener("change", () => handlePaperFile(el.paperCameraInput));
  el.paperPhotoInput.addEventListener("change", () => handlePaperFile(el.paperPhotoInput));

  el.removePaperBtn.addEventListener("click", () => {
    state.editor.handwritingPhoto = "";
    markEditorDirty();
    setScanStatus("", "");
    renderEditorPaper();
  });

  el.scanPaperBtn.addEventListener("click", scanPaperWithOpenAI);

  document.querySelectorAll("[data-assist-tab]").forEach((btn) => {
    btn.addEventListener("click", () => setAssistTab(btn.getAttribute("data-assist-tab")));
  });

  el.recordVoiceBtn.addEventListener("click", toggleVoiceRecording);
  el.buildFromVoiceBtn.addEventListener("click", () => {
    const text = el.voiceDictationInput.value.trim();
    if (!text) {
      showToast("Record your voice or dictate into the box first!");
      el.voiceDictationInput.focus();
      return;
    }
    sendVoiceToOpenAI({ transcript: text });
  });

  el.addHighlightBtn.addEventListener("click", () => {
    state.editor.highlights.push("");
    renderHighlightsEditor();
    const inputs = el.highlightsEditorList.querySelectorAll("input");
    if (inputs.length) inputs[inputs.length - 1].focus();
  });

  el.houseForm.addEventListener("submit", submitHouseForm);
  el.deleteHouseBtn.addEventListener("click", deleteCurrentHouse);

  // Login Modal
  document.getElementById("closeLoginModalBtn").addEventListener("click", closeLoginModal);
  el.loginModalBackdrop.addEventListener("click", (e) => {
    if (e.target === el.loginModalBackdrop) closeLoginModal();
  });
  el.loginForm.addEventListener("submit", handleEmailLogin);
  el.googleLoginBtn.addEventListener("click", handleGoogleLogin);

  // OpenAI Key Modal
  el.openAiKeyBtn.addEventListener("click", openKeyModal);
  document.getElementById("closeKeyModalBtn").addEventListener("click", closeKeyModal);
  document.getElementById("cancelKeyBtn").addEventListener("click", closeKeyModal);
  el.keyModalBackdrop.addEventListener("click", (e) => {
    if (e.target === el.keyModalBackdrop) closeKeyModal();
  });
  el.keyForm.addEventListener("submit", submitOpenAiKey);

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!el.loginModalBackdrop.hidden) closeLoginModal();
    else if (!el.keyModalBackdrop.hidden) closeKeyModal();
    else if (!el.editorModalBackdrop.hidden) requestCloseEditorModal();
    else if (!el.detailModalBackdrop.hidden) closeDetailModal();
  });
}

function initFirebaseListeners() {
  getRedirectResult(auth).catch(() => {});

  onAuthStateChanged(auth, async (user) => {
    state.user = user;
    state.isAuthorized = false;
    state.userRole = "teacher";
    state.userAdminName = "";
    state.authReady = true;

    if (user && user.email) {
      try {
        const adminSnap = await getDoc(doc(db, "gingllow_admins", user.email.toLowerCase()));
        if (adminSnap.exists()) {
          const data = adminSnap.data() || {};
          state.isAuthorized = true;
          state.userRole = data.role === "admin" ? "admin" : "teacher";
          state.userAdminName = String(data.name || "");
        } else {
          await signOut(auth);
          state.user = null;
          state.isAuthorized = false;
          showToast("That account isn't on the Gingllow teacher list yet. Ask Paul to add your email!");
        }
      } catch (_) {
        state.isAuthorized = false;
      }
    }

    updateAuthUI();
    if (isSignedIn()) {
      await loadTeacherOpenAiKey();
      await seedExamplesIfFirstTeacherLogin();
    } else {
      state.firestoreOpenAiKey = "";
      updateKeyStatusPill();
    }
  });

  // Real-time houses feed
  onSnapshot(
    collection(db, "gingllow_houses"),
    (snapshot) => {
      state.firestoreListings = snapshot.docs.map((d) => ({ id: d.id, ...d.data() }));
      state.listingsLoaded = true;
      renderAll();
      if (state.activeDetailId) {
        const current = getAllListings().find((x) => x.id === state.activeDetailId);
        if (current) updateDetailVoteButton();
      }
    },
    (err) => {
      state.listingsLoaded = true;
      showToast("Firestore sync error: " + (err.message || "check connection"));
      renderAll();
    }
  );

  // Real-time settings listener (examples cleared toggle)
  onSnapshot(doc(db, "gingllow_meta", "settings"), (snap) => {
    state.examplesCleared = Boolean(snap.exists() && snap.data().examplesCleared);
    renderAll();
  });
}

/* --------------------------------------------------------------------------
   Boot
   -------------------------------------------------------------------------- */
populateTeacherDropdowns();
bindEvents();
checkLocalServerStatus();
initFirebaseListeners();
renderAll();
