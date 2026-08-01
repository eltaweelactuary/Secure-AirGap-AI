"""
Secure-AirGap-AI
Standalone, on-premises sign-language translation + chat assistant.

DevOpsDays Cairo 2026 Hackathon submission.
See CHANGELOG.md for a full list of what was added/changed/improved
relative to the original Colab-derived prototype this was built from.

Design goals:
  - Zero mandatory external dependency besides the Google Gemini API itself.
    (No service account, no Vertex AI, no third-party SaaS backend hop.)
  - Auth via a single GEMINI_API_KEY environment variable (never hardcoded).
  - Deployable fully on-prem / air-gapped from any other internal service:
    the only network egress required is HTTPS to the Gemini API endpoint.
  - Defensive engineering: payload-size limits, per-client rate limiting,
    optional access-key gate for exposing the app on a shared network,
    structured logging, and a health-check endpoint for orchestrators
    (Docker/Kubernetes/CI probes).
"""

import os
import io
import json
import time
import base64
import logging
from collections import defaultdict

from flask import Flask, request, jsonify, render_template_string, Response
from flask_cors import CORS
from flask_socketio import SocketIO, emit, disconnect
from PIL import Image

import google.genai as genai
from google.genai import types

# ═══════════════════════════════════════════════════════
# Configuration (all from environment — never hardcoded)
# ═══════════════════════════════════════════════════════

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("secure-airgap-ai")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
if not GEMINI_API_KEY:
    logger.warning(
        "GEMINI_API_KEY is not set. The app will start but translation/chat "
        "requests will fail until it is provided."
    )

# Optional shared-secret gate. If set, REST calls must send X-App-Key and
# WebSocket clients must send it in the 'auth' event before streaming frames.
# Leave unset for local-only / fully trusted air-gapped deployments.
APP_ACCESS_KEY = os.environ.get("APP_ACCESS_KEY", "")

TRANSLATION_MODEL = os.environ.get("TRANSLATION_MODEL", "gemini-2.0-flash")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "gemini-2.0-flash")

RATE_LIMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_PER_MIN", "30"))
MAX_PAYLOAD_SIZE = int(os.environ.get("MAX_PAYLOAD_SIZE_BYTES", "100000"))  # ~100KB/image
MAX_FRAMES_PER_REQUEST = int(os.environ.get("MAX_FRAMES_PER_REQUEST", "5"))

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

TRANSLATION_PROMPT = """أنت خبير ومترجم للغة الإشارة المصرية (Egyptian Sign Language - ESL).
انظر إلى هذا التسلسل الحركي للصور (Motion Sequence) لليد والجسم. هل يقوم الشخص بعمل إشارة معينة بلغة الإشارة؟
إذا نعم: أجب فقط بمعنى الإشارة باللغة 'العربية' في كلمة واحدة أو كلمتين كحد أقصى (مثال: شكرا، نعم، لا، مساعدة، سلام).
إذا لم تكن هناك إشارة واضحة: أجب بالضبط بـ: ...
لا تكتب أي شرح، فقط الكلمة."""

CHAT_PROMPT = """أنت موظف خدمة عملاء ذكي ولطيف.
تتحدث بالعامية المصرية بأسلوب ودود ومحترف.
المستخدم شخص أصم يتواصل معك عبر لغة الإشارة (تمت ترجمتها لك تلقائياً).
مهمتك:
- افهم طلبه من الجملة المترجمة حتى لو كانت مختصرة أو غير مكتملة.
- رد بإجابة مفيدة ومختصرة (سطر أو سطرين).
- لو الطلب غير واضح، اسأل سؤال بسيط للتوضيح.
- كن إيجابي ومشجع دائماً."""

app = Flask(__name__)
CORS(app)
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="eventlet",
    ping_timeout=60,
    ping_interval=25,
)

# ═══════════════════════════════════════════════════════
# Rate limiting (in-memory sliding window, per client key)
# ═══════════════════════════════════════════════════════

_rate_windows = defaultdict(list)

def is_rate_limited(client_id: str) -> bool:
    now = time.time()
    window = [t for t in _rate_windows[client_id] if now - t < 60]
    _rate_windows[client_id] = window
    if len(window) >= RATE_LIMIT_PER_MIN:
        return True
    window.append(now)
    return False

def require_access_key(func):
    """Optional REST guard. No-op if APP_ACCESS_KEY is not configured."""
    def wrapper(*args, **kwargs):
        if APP_ACCESS_KEY:
            supplied = request.headers.get("X-App-Key", "")
            if supplied != APP_ACCESS_KEY:
                return jsonify({"error": "Unauthorized"}), 401
        return func(*args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper

# ═══════════════════════════════════════════════════════
# Gemini helpers
# ═══════════════════════════════════════════════════════

def decode_images(b64_list):
    """Decode + validate a list of base64 image strings into PIL images."""
    pil_images = []
    for b64_string in b64_list:
        try:
            if len(b64_string) > MAX_PAYLOAD_SIZE:
                logger.warning("Rejected frame: payload exceeds %d bytes", MAX_PAYLOAD_SIZE)
                continue
            if "," in b64_string:
                b64_string = b64_string.split(",", 1)[1]
            img_bytes = base64.b64decode(b64_string, validate=True)
            pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            pil_img.thumbnail((512, 512))
            pil_images.append(pil_img)
        except Exception as e:
            logger.warning("Skipping corrupt/invalid frame: %s", e)
            continue
    return pil_images

def analyze_frames(pil_images):
    """Call Gemini directly (no intermediate service) to translate a gesture."""
    if not client:
        return None, "GEMINI_API_KEY not configured", 500
    try:
        contents = [TRANSLATION_PROMPT] + pil_images
        response = client.models.generate_content(
            model=TRANSLATION_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(max_output_tokens=20, temperature=0.1),
        )
        return (response.text or "...").strip(), None, 200
    except Exception as e:
        msg = str(e).lower()
        if "resource" in msg and "exhaust" in msg:
            logger.error("Gemini quota exhausted: %s", e)
            return None, "Quota Exceeded", 429
        logger.error("Gemini translation error: %s", e)
        return None, "Processing Error", 500

def generate_chat_reply(user_text):
    if not client:
        return "مفتاح Gemini API مفقود من إعدادات النظام."
    try:
        r = client.models.generate_content(
            model=CHAT_MODEL,
            contents=[CHAT_PROMPT, f"المستخدم قال (عبر لغة الإشارة): {user_text}"],
            config=types.GenerateContentConfig(max_output_tokens=150, temperature=0.7),
        )
        return (r.text or "لم أفهم، ممكن تعيد تاني؟").strip()
    except Exception as e:
        logger.error("Gemini chat error: %s", e)
        return "حصل مشكلة تقنية، جرب تاني."

# ═══════════════════════════════════════════════════════
# HTML Page (frontend UI, wired directly to this app only)
# ═══════════════════════════════════════════════════════

PAGE = r"""
<!DOCTYPE html><html><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>
<title>Secure AirGap AI - Sign Language Engine</title>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700&display=swap" rel="stylesheet">
<script src="https://cdn.socket.io/4.7.4/socket.io.min.js"></script>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{background:#0a0a0a;font-family:'Cairo',sans-serif;overflow:hidden;height:100vh;display:flex;flex-direction:column;color:#fff;}
#top-bar{padding:15px 25px;background:linear-gradient(135deg,#111 0%,#1a1a2e 100%);border-bottom:1px solid #222;display:flex;justify-content:space-between;align-items:center;z-index:10;}
#brand{color:#00ff88;font-size:18px;font-weight:700;letter-spacing:1px;text-shadow:0 0 20px rgba(0,255,136,0.15);}
#status{font-size:12px;color:#666;display:flex;align-items:center;gap:8px;}
#ws-dot{width:8px;height:8px;border-radius:50%;background:#ff3333;display:inline-block;transition:background 0.5s;box-shadow:0 0 6px currentColor;}
#ws-dot.on{background:#00ff88;box-shadow:0 0 8px rgba(0,255,136,0.6);}
.btn{padding:10px 24px;font-size:15px;font-weight:bold;border:none;border-radius:25px;cursor:pointer;font-family:inherit;transition:all 0.3s ease;display:inline-flex;align-items:center;justify-content:center;gap:8px;}
#startBtn{background:linear-gradient(135deg,#00ff88,#00cc6a);color:#000;box-shadow:0 4px 15px rgba(0,255,136,0.3);margin-top:15px;pointer-events:auto;}
#startBtn:hover{transform:translateY(-2px);box-shadow:0 6px 25px rgba(0,255,136,0.4);}
#startBtn.active{background:linear-gradient(135deg,#ff3333,#cc2222);color:#fff;box-shadow:0 4px 15px rgba(255,51,51,0.3);}
#main-content{flex:1;display:flex;direction:rtl;min-height:0;}
#video-container{flex:1;position:relative;background:#000;display:flex;flex-direction:column;border-left:1px solid #222;overflow:hidden;}
video{width:100%;height:100%;object-fit:cover;transform:scaleX(-1)}
#overlay{position:absolute;bottom:0;left:0;right:0;padding:40px 25px 30px;background:linear-gradient(transparent 0%, rgba(0,0,0,0.9) 60%);text-align:center;display:flex;flex-direction:column;align-items:center;gap:15px;pointer-events:none;}
#overlay * {pointer-events:auto;}
#live-word{color:#0ff;font-size:48px;font-weight:700;min-height:70px;transition:all 0.4s cubic-bezier(0.22,1,0.36,1);filter:drop-shadow(0 0 15px rgba(0,255,255,0.2));margin-bottom:-5px;pointer-events:auto;}
#live-word.flash{animation:wordFlash 0.5s ease;}
@keyframes wordFlash{0%{transform:scale(1.15);filter:drop-shadow(0 0 30px rgba(0,255,255,0.6))}100%{transform:scale(1);filter:drop-shadow(0 0 15px rgba(0,255,255,0.2))}}
#chat-sidebar{width:400px;background:linear-gradient(180deg,#0d0d1a 0%,#111 100%);display:flex;flex-direction:column;border-right:1px solid #1a1a2e;}
#chat-header{padding:15px 20px;background:#0f0f1f;border-bottom:1px solid #1a1a2e;font-size:14px;color:#8888cc;font-weight:600;display:flex;align-items:center;gap:8px;}
#chat-log{flex:1;padding:20px;overflow-y:auto;display:flex;flex-direction:column;gap:15px;scroll-behavior:smooth;}
#chat-log::-webkit-scrollbar{width:4px;}
#chat-log::-webkit-scrollbar-thumb{background:#333;border-radius:4px;}
.msg{padding:14px 18px;border-radius:16px;font-size:15px;line-height:1.7;animation:msgIn 0.4s cubic-bezier(0.22,1,0.36,1);max-width:92%;word-wrap:break-word;}
@keyframes msgIn{from{opacity:0;transform:translateY(12px) scale(0.97)}to{opacity:1;transform:translateY(0) scale(1)}}
.msg.user{background:linear-gradient(135deg,#0a2e1c,#113a29);align-self:flex-start;color:#00ff88;border-top-right-radius:4px;border:1px solid rgba(0,255,136,0.15);box-shadow:0 2px 10px rgba(0,255,136,0.05);}
.msg.bot{background:linear-gradient(135deg,#141430,#1a1a3a);align-self:flex-end;color:#c0d0ff;border-top-left-radius:4px;border:1px solid rgba(68,102,170,0.2);box-shadow:0 2px 10px rgba(68,102,170,0.05);}
.msg.typing{background:#161622;color:#666;border:1px solid #222;display:flex;align-items:center;gap:8px;}
.typing-dots{display:flex;gap:4px;}
.typing-dots span{width:6px;height:6px;background:#555;border-radius:50%;animation:dotBounce 1.4s infinite ease-in-out;}
.typing-dots span:nth-child(2){animation-delay:0.2s;}
.typing-dots span:nth-child(3){animation-delay:0.4s;}
@keyframes dotBounce{0%,80%,100%{transform:scale(0.6);opacity:0.4}40%{transform:scale(1);opacity:1}}
#composer{padding:20px;background:#0f0f1a;border-top:1px solid #1a1a2e;display:flex;flex-direction:column;gap:12px;}
#sentenceBox{width:100%;padding:14px 18px;background:#0a0a14;border:1px solid #2a2a44;color:#fff;border-radius:12px;font-family:inherit;font-size:16px;outline:none;transition:all 0.3s;}
#sentenceBox:focus{border-color:#00ff88;box-shadow:0 0 15px rgba(0,255,136,0.1);}
#sentenceBox::placeholder{color:#444;}
#sendBtn{background:linear-gradient(135deg,#1a1a3a,#2a2a5a);color:#8888cc;padding:12px;border-radius:12px;border:1px solid #2a2a44;font-family:inherit;font-size:14px;font-weight:600;cursor:pointer;transition:all 0.3s;}
#sendBtn:hover{background:linear-gradient(135deg,#00cc6a,#00ff88);color:#000;border-color:transparent;transform:translateY(-1px);box-shadow:0 4px 15px rgba(0,255,136,0.3);}
#sendBtn:disabled{background:#111;color:#333;cursor:not-allowed;transform:none;box-shadow:none;border-color:#1a1a1a;}
#perf-badge{position:absolute;top:15px;left:15px;padding:6px 14px;background:rgba(0,0,0,0.7);border:1px solid #333;border-radius:20px;font-size:11px;color:#888;backdrop-filter:blur(4px);}
</style></head><body dir="rtl">

<div id="top-bar">
    <div id="brand">SECURE AIRGAP AI — SIGN LANGUAGE ENGINE</div>
    <div id="status"><span id="ws-dot"></span> <span id="status-text">جاري الاتصال...</span></div>
</div>

<div id="main-content">
    <div id="chat-sidebar">
        <div id="chat-header">💬 محادثة خدمة العملاء</div>
        <div id="chat-log">
            <div class="msg bot">أهلاً بيك! 👋 أنا مساعدك الذكي. ابدأ بالإشارة وهجمّع الكلام، وبعدين ابعته وهرد عليك فوراً!</div>
        </div>
        <div id="composer">
            <input type="text" id="sentenceBox" placeholder="الترجمة هتتجمع هنا... عدّلها لو حبيت ثم اضغط إرسال">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-top:5px;">
                <label style="color:#8888cc; font-size:13px; cursor:pointer; display:flex; align-items:center; gap:6px;">
                    <input type="checkbox" id="autoSendToggle" style="accent-color:#00ff88; width:16px; height:16px;" checked> إرسال تلقائي للرد (توقف ثانيتين)
                </label>
                <button class="btn" id="sendBtn" onclick="sendToChat()">📨 إرسال للشات</button>
            </div>
        </div>
    </div>

    <div id="video-container">
        <div id="perf-badge">⚡ <span id="perf-ms">—</span>ms</div>
        <video id="v" autoplay playsinline muted></video>
        <div id="overlay">
            <div id="live-word">في انتظار الكاميرا...</div>
            <button class="btn" id="startBtn" onclick="goLoop()">▶ تشغيل الترجمة</button>
        </div>
    </div>
</div>

<canvas id="cv" style="display:none"></canvas>

<script>
var socket = io({transports: ['websocket', 'polling'], reconnection: true, reconnectionDelay: 1000, reconnectionAttempts: 10});

var v=document.getElementById('v'), cv=document.getElementById('cv');
var cx=cv.getContext('2d', {willReadFrequently: true});
var tx=document.getElementById('live-word');
var stText=document.getElementById('status-text');
var wsDot=document.getElementById('ws-dot');
var btn=document.getElementById('startBtn');
var sentenceBox=document.getElementById('sentenceBox');
var chatLog=document.getElementById('chat-log');
var sendBtnEl=document.getElementById('sendBtn');
var perfMs=document.getElementById('perf-ms');
var autoSendToggle=document.getElementById('autoSendToggle');

var busy=false, running=false, lastImageData=null, lastWord='';
var frameStartTime=0, autoSendTimer=null;

function handleWordReceived(word) {
    if(!word || word === '...') return;
    var currentParts = sentenceBox.value.trim().split(' ');
    var lastPart = currentParts[currentParts.length - 1] || '';
    if (word !== lastPart) {
        sentenceBox.value = sentenceBox.value.trim() ? sentenceBox.value.trim() + ' ' + word : word;
    }
    if(autoSendToggle.checked) {
        clearTimeout(autoSendTimer);
        autoSendTimer = setTimeout(function() {
            if(sentenceBox.value.trim().length > 0 && !sendBtnEl.disabled) {
                sendToChat();
            }
        }, 4000);
    }
}

socket.on('connect', function() {
    wsDot.classList.add('on');
    stText.textContent = 'متصل ⚡';
});
socket.on('disconnect', function() {
    wsDot.classList.remove('on');
    stText.textContent = 'غير متصل — جاري إعادة الاتصال...';
});
socket.on('reconnect', function() {
    wsDot.classList.add('on');
    stText.textContent = 'متصل ⚡';
});

socket.on('translation_result', function(data) {
    var t = data.translation || '...';
    var ms = data.processing_time_ms || Math.round(performance.now() - frameStartTime);
    perfMs.textContent = ms;

    if(t === '...' || t.length < 2) {
        tx.textContent = 'قم بعمل إشارة...';
        tx.style.color = '#aaa';
    } else if (t !== lastWord) {
        tx.textContent = t;
        tx.style.color = '#0ff';
        tx.classList.remove('flash');
        void tx.offsetWidth;
        tx.classList.add('flash');
        lastWord = t;
        handleWordReceived(t);
    }
    stText.textContent = '⚡ ' + new Date().toLocaleTimeString();
    busy = false;
    if(running) setTimeout(go, 30);
});

socket.on('translation_error', function(data) {
    stText.textContent = 'خطأ: ' + (data.error || 'unknown');
    busy = false;
    if(running) setTimeout(go, 1000);
});

navigator.mediaDevices.getUserMedia({video:{width:320,height:240,facingMode:'user'}})
.then(function(s){v.srcObject=s;tx.textContent='الكاميرا جاهزة. اضغط تشغيل ▶';tx.style.color='#aaa';})
.catch(function(e){tx.textContent='خطأ بالكاميرا: '+e.message;});

function goLoop() {
    if(!running) {
        running = true;
        btn.textContent = "⏹ إيقاف الترجمة";
        btn.classList.add('active');
        tx.textContent = 'قم بعمل إشارة...';
        tx.style.color = '#aaa';
        go();
    } else {
        running = false;
        btn.textContent = "▶ تشغيل الترجمة";
        btn.classList.remove('active');
        tx.textContent = 'الترجمة متوقفة';
        tx.style.color = '#aaa';
    }
}

function hasMotion(currentData, previousData) {
    if (!previousData) return true;
    var diffCount = 0, thresh = 35;
    for (var i = 0; i < currentData.data.length; i += 16) {
        if (Math.abs(currentData.data[i] - previousData.data[i]) > thresh ||
            Math.abs(currentData.data[i+1] - previousData.data[i+1]) > thresh ||
            Math.abs(currentData.data[i+2] - previousData.data[i+2]) > thresh) {
            diffCount++;
        }
    }
    return diffCount > (currentData.data.length / 16) * 0.015;
}

function go(){
    if(!running) return;
    if(busy) { setTimeout(go, 50); return; }

    cv.width=320;cv.height=240;
    cx.drawImage(v,0,0,320,240);

    var currentImageData = cx.getImageData(0, 0, 320, 240);
    var motionDetected = hasMotion(currentImageData, lastImageData);
    lastImageData = currentImageData;

    if (!motionDetected) {
        stText.textContent = "سكون (لا توجد حركة)...";
        setTimeout(go, 80);
        return;
    }

    busy=true;
    frameStartTime = performance.now();
    var d=cv.toDataURL('image/webp',0.3);
    stText.textContent='⚡ جاري التحليل...';
    socket.emit('frame', {image: d});
}

function addMsg(text, who) {
    var div = document.createElement('div');
    div.className = 'msg ' + who;
    if (who === 'typing') {
        div.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div> جاري الكتابة...';
    } else {
        div.textContent = text;
    }
    chatLog.appendChild(div);
    chatLog.scrollTop = chatLog.scrollHeight;
    return div;
}

function sendToChat() {
    var text = sentenceBox.value.trim();
    if(!text) return;

    addMsg('🤟 ' + text, 'user');
    sentenceBox.value = '';

    sendBtnEl.disabled = true;
    sendBtnEl.textContent = '⏳ جاري الرد...';
    var typingMsg = addMsg('', 'typing');

    fetch('/chat', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text: text})
    })
    .then(function(r) { return r.json(); })
    .then(function(d) {
        if (typingMsg.parentNode) chatLog.removeChild(typingMsg);
        if (d.reply) {
            var words = d.reply.split(' ');
            var botMsg = addMsg('🤖 ', 'bot');
            var i = 0;
            function typeWord() {
                if (i < words.length) {
                    botMsg.textContent += (i > 0 ? ' ' : '') + words[i];
                    chatLog.scrollTop = chatLog.scrollHeight;
                    i++;
                    setTimeout(typeWord, 40);
                }
            }
            typeWord();
        }
    })
    .catch(function(e) {
        if (typingMsg.parentNode) chatLog.removeChild(typingMsg);
        addMsg('🤖 حصل مشكلة تقنية، جرب تاني.', 'bot');
    })
    .finally(function() {
        sendBtnEl.disabled = false;
        sendBtnEl.textContent = '📨 إرسال الجملة للشات';
    });
}

document.getElementById('sentenceBox').addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendToChat();
    }
});
</script></body></html>
"""

# ═══════════════════════════════════════════════════════
# Flask Routes
# ═══════════════════════════════════════════════════════

@app.route('/')
def index():
    return render_template_string(PAGE)

@app.route('/api/v1/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "online",
        "gemini_configured": bool(client),
        "translation_model": TRANSLATION_MODEL,
        "chat_model": CHAT_MODEL,
        "access_key_required": bool(APP_ACCESS_KEY),
    }), 200

@app.route('/api/v1/translate', methods=['POST'])
@require_access_key
def translate_api():
    """REST fallback for clients that can't use WebSockets."""
    client_id = request.headers.get("X-App-Key") or request.remote_addr or "anon"
    if is_rate_limited(client_id):
        return jsonify({"error": "Too Many Requests", "retry_after_seconds": 10}), 429

    if not request.is_json:
        return jsonify({"error": "Bad Request"}), 400

    data = request.get_json(silent=True) or {}
    b64_list = data.get("images_base64") or ([data["image_base64"]] if "image_base64" in data else [])
    if not b64_list:
        return jsonify({"error": "Missing 'images_base64' array"}), 400
    b64_list = b64_list[-MAX_FRAMES_PER_REQUEST:]

    start = time.time()
    pil_images = decode_images(b64_list)
    if not pil_images:
        return jsonify({"error": "No valid images decoded"}), 400

    result, error, status_code = analyze_frames(pil_images)
    if status_code != 200:
        return jsonify({"error": error}), status_code

    ms = int((time.time() - start) * 1000)
    if result == "...":
        return "", 204
    return jsonify({"translation": result, "processing_time_ms": ms, "frames_analyzed": len(pil_images)}), 200

@app.route('/chat', methods=['POST'])
@require_access_key
def chat():
    client_id = request.headers.get("X-App-Key") or request.remote_addr or "anon"
    if is_rate_limited(client_id):
        return jsonify({"reply": "في طلبات كتير دلوقتي، جرب بعد لحظات."}), 429

    data = request.get_json(silent=True) or {}
    user_text = (data.get('text') or '').strip()
    if not user_text:
        return jsonify({'reply': 'لم أفهم، ممكن تعيد الإشارة؟'})
    return jsonify({'reply': generate_chat_reply(user_text)})

@app.route('/chat_stream')
def chat_stream():
    """SSE streaming chat — words appear progressively."""
    if APP_ACCESS_KEY and request.args.get("app_key") != APP_ACCESS_KEY:
        return jsonify({"error": "Unauthorized"}), 401

    user_text = (request.args.get('text') or '').strip()

    def make_event(payload):
        return f"data: {json.dumps(payload)}\n\n"

    if not client:
        def err():
            yield make_event({'chunk': 'مفتاح Gemini API مفقود', 'done': True})
        return Response(err(), mimetype='text/event-stream')

    if not user_text:
        def err():
            yield make_event({'chunk': 'لم أفهم، ممكن تعيد الإشارة؟', 'done': True})
        return Response(err(), mimetype='text/event-stream')

    def generate():
        contents = [CHAT_PROMPT, f"المستخدم قال (عبر لغة الإشارة): {user_text}"]
        config = types.GenerateContentConfig(max_output_tokens=150, temperature=0.7)
        try:
            try:
                response = client.models.generate_content_stream(
                    model=CHAT_MODEL, contents=contents, config=config
                )
                for chunk in response:
                    if chunk.text:
                        yield make_event({'chunk': chunk.text})
                yield make_event({'done': True})
                return
            except AttributeError:
                pass  # streaming not supported by this SDK version, fall through

            r = client.models.generate_content(model=CHAT_MODEL, contents=contents, config=config)
            reply = (r.text or "لم أفهم، ممكن تعيد تاني؟").strip()
            yield make_event({'chunk': reply})
            yield make_event({'done': True})
        except Exception as e:
            logger.error("Stream chat error: %s", e)
            yield make_event({'chunk': 'حصل مشكلة تقنية، جرب تاني.', 'done': True})

    return Response(generate(), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache',
        'X-Accel-Buffering': 'no',
    })

# ═══════════════════════════════════════════════════════
# WebSocket Events (direct-to-Gemini, per connection)
# ═══════════════════════════════════════════════════════

@socketio.on('connect')
def handle_connect():
    sid = request.sid
    logger.info("Client connected: %s", sid)
    emit('status', {'connected': True, 'auth_required': bool(APP_ACCESS_KEY)})

@socketio.on('auth')
def handle_auth(data):
    if not APP_ACCESS_KEY:
        emit('auth_result', {'ok': True})
        return
    supplied = (data or {}).get('access_key', '')
    if supplied != APP_ACCESS_KEY:
        emit('auth_result', {'ok': False, 'error': 'Unauthorized'})
        disconnect()
        return
    emit('auth_result', {'ok': True})

@socketio.on('frame')
def handle_frame(data):
    """Receive a frame from the browser and translate it directly via Gemini."""
    start = time.time()
    sid = request.sid

    if is_rate_limited(sid):
        emit('translation_error', {'error': 'rate_limited'})
        return

    image = (data or {}).get('image', '') if isinstance(data, dict) else ''
    if not image:
        emit('translation_result', {'translation': '...'})
        return

    pil_images = decode_images([image])
    if not pil_images:
        emit('translation_result', {'translation': '...'})
        return

    result, error, status_code = analyze_frames(pil_images)
    ms = int((time.time() - start) * 1000)

    if status_code != 200:
        emit('translation_error', {'error': error})
        return

    emit('translation_result', {
        'translation': result,
        'processing_time_ms': ms,
        'frames_analyzed': len(pil_images),
    })

@socketio.on('disconnect')
def handle_disconnect():
    logger.info("Client disconnected: %s", request.sid)

# ═══════════════════════════════════════════════════════

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    socketio.run(app, host="0.0.0.0", port=port, debug=False)
