(function () {
  'use strict';
  function invitation(value) {
    if (typeof value !== 'string' || value.length > 128) return false;
    var match = /^https:\/\/arcade\.paulsnider\.net:([1-9][0-9]{3,4})\/\?room=([A-Za-z0-9_-]+)$/.exec(value);
    if (!match || match[0] !== value) return false;
    var port = Number(match[1]);
    if (port === 8793) return /^[a-f0-9]{36}$/.test(match[2]);
    return port >= 49152 && port <= 65535 && match[2].length === 32;
  }
  if (typeof document === 'undefined') { module.exports = invitation; return; }
  function el(id) { return document.getElementById(id); }
  var video = el('preview'), canvas = document.createElement('canvas');
  var stream, timer, timeout, session = 0, active = false, nativeReader;
  var initial = el('status').textContent;
  function message(text) { el('status').textContent = text; }
  function release(s) { if (s) s.getTracks().forEach(function (track) { track.stop(); }); }
  function stop() {
    session++;
    active = false;
    clearTimeout(timer);
    clearTimeout(timeout);
    release(stream);
    stream = null;
    video.srcObject = null;
    video.hidden = true;
    el('art').hidden = false;
    el('scan').textContent = 'Scan QR code';
    canvas.width = 0;
  }
  function finish(value, live, id) {
    if (session !== id) return;
    if (invitation(value)) {
      stop();
      message('Opening your controller…');
      window.location.replace(value);
    } else if (live) {
      if (value) message('That isn’t an Arcade invite. Point at your player’s code.');
      timer = setTimeout(function () { frame(id); }, 160);
    } else {
      message('No Arcade invite found. Try a closer photo with the whole code visible.');
    }
  }
  function decode(source,w,h,live,id) {
    var scale = Math.min(1, (live ? 860 : 1800) / Math.max(w,h));
    canvas.width = Math.round(w*scale);
    canvas.height = Math.round(h*scale);
    var ctx = canvas.getContext('2d', {willReadFrequently:true});
    ctx.drawImage(source,0,0,canvas.width,canvas.height);
    function local() {
      if (session !== id) return;
      if (!window.jsQR) {
        stop();
        message('Scanner unavailable. Check Wi-Fi and reload this page.');
        return;
      }
      var pixels = ctx.getImageData(0,0,canvas.width,canvas.height);
      var result = window.jsQR(pixels.data,pixels.width,pixels.height,{inversionAttempts:'dontInvert'});
      finish(result && result.data,live,id);
    }
    if (nativeReader) {
      nativeReader.detect(canvas).then(function (results) {
        if (results.length) finish(results[0].rawValue,live,id);
        else if (live) finish(null,true,id);
        else local();
      },function () { nativeReader = null; local(); });
    } else local();
  }
  function frame(id) {
    if (id !== session) return;
    if (video.readyState < 2 || !video.videoWidth) { finish(null,true,id); return; }
    decode(video,video.videoWidth,video.videoHeight,true,id);
  }
  function scan() {
    if (active) { stop(); message(initial); return; }
    stop();
    var id = session;
    function unavailable() {
      if (id !== session) return;
      stop();
      message('Camera unavailable. Allow camera access in your browser or choose a photo of the QR code.');
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { unavailable(); return; }
    active = true;
    el('scan').textContent = 'Stop scanning';
    message('Allow camera access, then fit the whole QR code in the frame.');
    timeout = setTimeout(function () {
      if (id !== session) return;
      stop(); message('Scanning paused. Scan again or choose a photo.');
    },60000);
    navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false}).then(function (s) {
      if (session !== id) { release(s); return; }
      stream = s;
      video.hidden = false;
      el('art').hidden = true;
      video.srcObject = s;
      video.muted = true;
      var playing = video.play();
      if (playing) playing.catch(unavailable);
      frame(id);
    },unavailable);
  }
  try { if (window.BarcodeDetector) nativeReader = new window.BarcodeDetector({formats:['qr_code']}); } catch (ignored) {}
  el('scan').onclick = scan;
  el('photo').onclick = function () { stop(); message(initial); el('file').click(); };
  el('file').onchange = function () {
    var file = this.files[0];
    if (!file) return;
    this.value = '';
    stop();
    if (file.size > 20000000) { message('Choose a smaller photo of your code.'); return; }
    var id = session, img = new Image(), url = URL.createObjectURL(file);
    img.onload = function () {
      URL.revokeObjectURL(url);
      if (id === session) decode(img,img.naturalWidth,img.naturalHeight,false,id);
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      if (id === session) message('Couldn’t read this image. Try a JPEG or PNG.');
    };
    message('Reading your photo…');
    img.src = url;
  };
  function reset() { stop(); message(initial); }
  window.addEventListener('pagehide',reset);
  document.addEventListener('visibilitychange',function () { if (document.hidden) reset(); });
}());
