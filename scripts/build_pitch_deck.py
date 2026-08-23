"""Build the English Secure-AirGap-AI judges presentation as a PowerPoint deck.

Run from the repository root:
    python scripts/build_pitch_deck.py

The deck is generated only from project-authored content. It does not fetch or embed
external artwork, data, or credentials.
"""

# fmt: off
# Coordinate and content blocks below are deliberately laid out for slide readability.
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "Secure-AirGap-AI_DevOpsDays_Cairo_2026.pptx"

# A high-contrast palette chosen for projection in a judging room.
NAVY = RGBColor(11, 20, 38)
NAVY_2 = RGBColor(19, 36, 67)
BLUE = RGBColor(44, 122, 230)
CYAN = RGBColor(38, 198, 218)
GREEN = RGBColor(62, 201, 142)
ORANGE = RGBColor(255, 176, 73)
RED = RGBColor(239, 93, 106)
WHITE = RGBColor(248, 250, 252)
MUTED = RGBColor(190, 205, 227)
PANEL = RGBColor(24, 43, 75)
PANEL_2 = RGBColor(30, 56, 96)


prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def rect(slide, left, top, width, height, color, radius=False, line=None):
    shape = slide.shapes.add_shape(
        MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE if radius else MSO_AUTO_SHAPE_TYPE.RECTANGLE,
        left,
        top,
        width,
        height,
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.color.rgb = line if line else color
    if radius:
        shape.adjustments[0] = 0.14
    return shape


def text_box(
    slide,
    text,
    left,
    top,
    width,
    height,
    size=18,
    color=WHITE,
    bold=False,
    align=PP_ALIGN.LEFT,
    font="Aptos",
    valign=MSO_ANCHOR.TOP,
):
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.clear()
    frame.margin_left = frame.margin_right = 0
    frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def bullet_list(slide, items, left, top, width, height, size=19, color=WHITE, gap=8):
    box = slide.shapes.add_textbox(left, top, width, height)
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = 0
    frame.margin_right = 0
    for index, item in enumerate(items):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = item
        paragraph.level = 0
        paragraph.font.name = "Aptos"
        paragraph.font.size = Pt(size)
        paragraph.font.color.rgb = color
        paragraph.space_after = Pt(gap)
        paragraph.bullet = True
    return box


def background(slide):
    rect(slide, 0, 0, prs.slide_width, prs.slide_height, NAVY)
    rect(slide, Inches(9.9), 0, Inches(3.45), prs.slide_height, NAVY_2)
    rect(slide, Inches(0), Inches(7.22), prs.slide_width, Inches(0.28), BLUE)


def header(slide, title, eyebrow="SECURE-AIRGAP-AI"):
    background(slide)
    rect(slide, Inches(0.56), Inches(0.48), Inches(0.72), Inches(0.08), CYAN)
    text_box(slide, eyebrow, Inches(0.56), Inches(0.67), Inches(4.7), Inches(0.28), 10, CYAN, True)
    text_box(slide, title, Inches(0.56), Inches(0.98), Inches(11.9), Inches(0.6), 28, WHITE, True)


def footer(slide, number):
    text_box(slide, "TEAM TAKAMOL  |  DEVOPSDAYS CAIRO 2026", Inches(0.56), Inches(6.91), Inches(5.5), Inches(0.18), 8, MUTED, True)
    text_box(slide, f"{number:02d}", Inches(12.25), Inches(6.88), Inches(0.48), Inches(0.2), 9, WHITE, True, PP_ALIGN.RIGHT)


def card(slide, title, body, left, top, width, height, accent=CYAN, body_size=14):
    rect(slide, left, top, width, height, PANEL, True, PANEL_2)
    rect(slide, left, top, Inches(0.08), height, accent, True, accent)
    text_box(slide, title, left + Inches(0.28), top + Inches(0.25), width - Inches(0.48), Inches(0.32), 14, accent, True)
    text_box(slide, body, left + Inches(0.28), top + Inches(0.72), width - Inches(0.48), height - Inches(0.9), body_size, WHITE)


def arrow(slide, left, top, width=Inches(0.4)):
    text_box(slide, "→", left, top, width, Inches(0.38), 24, CYAN, True, PP_ALIGN.CENTER)


def add_title_slide():
    slide = prs.slides.add_slide(BLANK)
    background(slide)
    rect(slide, Inches(0.62), Inches(0.72), Inches(1.35), Inches(0.1), CYAN)
    text_box(slide, "DEVOPSDAYS CAIRO 2026  ·  TEAM TAKAMOL", Inches(0.62), Inches(1.08), Inches(7.6), Inches(0.35), 12, CYAN, True)
    text_box(slide, "Secure-AirGap-AI", Inches(0.62), Inches(1.62), Inches(9.2), Inches(0.78), 42, WHITE, True)
    text_box(slide, "Local-first accessibility AI\nwith controlled Gemini egress", Inches(0.62), Inches(2.5), Inches(8.6), Inches(1.0), 25, MUTED)
    rect(slide, Inches(0.62), Inches(4.2), Inches(6.7), Inches(1.25), PANEL, True, PANEL_2)
    text_box(slide, "Egyptian Sign Language  →  Arabic text  →  Customer-service assistance", Inches(0.92), Inches(4.58), Inches(6.1), Inches(0.44), 17, WHITE, True, PP_ALIGN.CENTER)
    card(slide, "THE PITCH", "A running AI service that is deployable, observable, security-aware, and free-tier resilient.", Inches(8.45), Inches(1.5), Inches(3.75), Inches(2.2), GREEN, 16)
    card(slide, "TECH STACK", "FastAPI · Socket.IO · Docker · GitHub Actions · Prometheus · Grafana · Gemini", Inches(8.45), Inches(4.0), Inches(3.75), Inches(1.5), CYAN, 15)
    text_box(slide, "Team Takamol", Inches(0.62), Inches(6.48), Inches(2.5), Inches(0.28), 13, WHITE, True)
    text_box(slide, "Accelerate Development with AI & DevOps", Inches(8.45), Inches(6.48), Inches(3.75), Inches(0.3), 11, MUTED, False, PP_ALIGN.RIGHT)


def add_problem_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "Accessibility meets operational reality")
    text_box(slide, "Sign-language AI prototypes often stop at the model demo.", Inches(0.58), Inches(1.7), Inches(7.6), Inches(0.36), 20, MUTED)
    card(slide, "COMMUNICATION GAP", "Deaf customers may depend on an interpreter or a text-only experience during customer-service journeys.", Inches(0.58), Inches(2.35), Inches(3.8), Inches(2.35), CYAN, 16)
    card(slide, "PROTOTYPE GAP", "A camera + model demo is not yet a deployable service: it lacks guardrails, monitoring, delivery evidence, and an explicit trust boundary.", Inches(4.72), Inches(2.35), Inches(3.8), Inches(2.35), ORANGE, 16)
    card(slide, "OUR CHALLENGE", "Turn an Egyptian Sign Language prototype into an operable AI service that a real DevOps team can run and audit.", Inches(8.86), Inches(2.35), Inches(3.8), Inches(2.35), GREEN, 16)
    text_box(slide, "We did not build only an AI experience. We built its operational backbone.", Inches(0.58), Inches(5.35), Inches(11.9), Inches(0.44), 23, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 2)


def add_journey_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "One accessible journey, with an operator’s discipline")
    steps = [
        ("1", "SIGN", "User signs naturally\nin the browser."),
        ("2", "PROTECT", "Motion gating and\ninput validation."),
        ("3", "TRANSLATE", "Gemini returns concise\nArabic interpretation."),
        ("4", "CORRECT", "User reviews the\naccumulated text."),
        ("5", "ASSIST", "Egyptian-Arabic\ncustomer-service reply."),
    ]
    start = Inches(0.5)
    for idx, (number, title, body) in enumerate(steps):
        x = start + Inches(idx * 2.55)
        rect(slide, x, Inches(2.2), Inches(2.08), Inches(2.35), PANEL, True, PANEL_2)
        rect(slide, x + Inches(0.18), Inches(2.42), Inches(0.45), Inches(0.45), BLUE, True, BLUE)
        text_box(slide, number, x + Inches(0.18), Inches(2.5), Inches(0.45), Inches(0.2), 12, WHITE, True, PP_ALIGN.CENTER)
        text_box(slide, title, x + Inches(0.18), Inches(3.08), Inches(1.7), Inches(0.26), 14, CYAN, True)
        text_box(slide, body, x + Inches(0.18), Inches(3.52), Inches(1.72), Inches(0.65), 13, WHITE)
        if idx < len(steps) - 1:
            arrow(slide, x + Inches(2.1), Inches(3.1), Inches(0.42))
    text_box(slide, "Designed for accessibility, with no application-side video persistence.", Inches(1.0), Inches(5.35), Inches(11.2), Inches(0.42), 22, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 3)


def add_architecture_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "Architecture: a visible, auditable trust boundary")
    card(slide, "BROWSER", "Arabic UI\nCamera\nMotion gate", Inches(0.6), Inches(2.2), Inches(2.2), Inches(2.05), CYAN, 15)
    arrow(slide, Inches(2.9), Inches(3.0), Inches(0.52))
    card(slide, "LOCAL RUNTIME", "FastAPI + Socket.IO\nAuth · validation · rate limits\nJSON logs · /health · /metrics", Inches(3.48), Inches(2.0), Inches(3.2), Inches(2.45), GREEN, 14)
    arrow(slide, Inches(6.78), Inches(3.0), Inches(0.52))
    card(slide, "GEMINI API", "Minimum inference payload only\nControlled HTTPS egress", Inches(7.38), Inches(2.2), Inches(2.35), Inches(2.05), ORANGE, 15)
    card(slide, "LOCAL OBSERVABILITY", "Prometheus scrapes /metrics\nGrafana visualizes the runtime", Inches(10.02), Inches(2.2), Inches(2.65), Inches(2.05), CYAN, 14)
    text_box(slide, "Local-first ≠ zero Internet. The data plane is local; one external AI boundary is explicit.", Inches(0.7), Inches(5.25), Inches(11.9), Inches(0.52), 21, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 4)


def add_free_tier_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "Free-tier AI engineering — not quota gambling")
    text_box(slide, "The failure mode: a webcam creates an uncontrolled request loop during a live demo.", Inches(0.58), Inches(1.68), Inches(11.5), Inches(0.36), 19, MUTED)
    controls = [
        ("MOTION GATING", "Browser sends one compressed frame only when movement matters.", CYAN),
        ("GLOBAL GOVERNOR", "Shared RPM cap and 3.5-second minimum interval protect a single free-tier budget.", GREEN),
        ("PAYLOAD BOUNDS", "Frame count, encoded bytes, image pixels, and chat length are capped.", ORANGE),
        ("VISIBLE RECOVERY", "A clear 429 retry path emits a Prometheus signal—no hidden retry storm.", RED),
    ]
    for idx, (title, body, accent) in enumerate(controls):
        x = Inches(0.6 + (idx % 2) * 6.12)
        y = Inches(2.35 + (idx // 2) * 1.72)
        card(slide, title, body, x, y, Inches(5.58), Inches(1.35), accent, 15)
    rect(slide, Inches(3.15), Inches(5.72), Inches(7.05), Inches(0.65), PANEL, True, PANEL_2)
    text_box(slide, "Predictable demo behavior · Sustainable free-tier usage · Better resilience", Inches(3.4), Inches(5.94), Inches(6.55), Inches(0.22), 15, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 5)


def add_devsecops_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "DevSecOps is executable, not a slide promise")
    rows = [
        ("Runtime", "Multi-stage image · non-root · read-only FS · no new privileges", GREEN),
        ("Secrets", "Docker secret mount · optional AWS Secrets Manager retrieval · no key in image or Git", CYAN),
        ("API", "Constant-time access key · safe handshake · rate and payload controls", ORANGE),
        ("Quality", "Black · Flake8 · Bandit · 21 tests · 81.61% coverage", GREEN),
        ("Supply chain", "Trivy CRITICAL/HIGH gate before GHCR publication", RED),
    ]
    for index, (title, body, accent) in enumerate(rows):
        y = Inches(1.78 + index * 0.83)
        rect(slide, Inches(0.65), y, Inches(2.1), Inches(0.6), accent, True, accent)
        text_box(slide, title.upper(), Inches(0.75), y + Inches(0.19), Inches(1.9), Inches(0.18), 11, NAVY, True, PP_ALIGN.CENTER)
        rect(slide, Inches(2.95), y, Inches(9.65), Inches(0.6), PANEL, True, PANEL_2)
        text_box(slide, body, Inches(3.2), y + Inches(0.17), Inches(9.15), Inches(0.22), 14, WHITE)
    text_box(slide, "Every control is represented in code or configuration that we can show live.", Inches(0.75), Inches(6.18), Inches(11.8), Inches(0.35), 20, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 6)


def add_observability_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "Observability: prove the service is operable")
    metrics = [
        ("REQUESTS", "Throughput + HTTP status", CYAN),
        ("LATENCY", "p50 / p95 / p99 + Gemini latency", GREEN),
        ("REALTIME", "Active WebSocket sessions", ORANGE),
        ("RESILIENCE", "Errors + free-tier protection events", RED),
    ]
    for index, (label, detail, accent) in enumerate(metrics):
        x = Inches(0.62 + index * 3.08)
        rect(slide, x, Inches(2.0), Inches(2.65), Inches(1.55), PANEL, True, PANEL_2)
        rect(slide, x + Inches(0.22), Inches(2.25), Inches(0.26), Inches(0.26), accent, True, accent)
        text_box(slide, label, x + Inches(0.6), Inches(2.22), Inches(1.78), Inches(0.22), 12, accent, True)
        text_box(slide, detail, x + Inches(0.22), Inches(2.78), Inches(2.2), Inches(0.45), 14, WHITE, True, PP_ALIGN.CENTER)
    card(slide, "DEMO MOMENT", "After two successful translations, open the provisioned Grafana dashboard to show request rate, latency, errors, translation outcomes, and quota-protection evidence.", Inches(1.1), Inches(4.45), Inches(11.1), Inches(1.25), CYAN, 16)
    footer(slide, 7)


def add_dora_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "DORA: evidence, not invented metrics")
    card(slide, "WHAT WE CAN PROVE TODAY", "Deployment-frequency evidence from successful main-branch image publications. Runtime reliability signals from Prometheus and Grafana.", Inches(0.65), Inches(2.0), Inches(5.85), Inches(2.45), GREEN, 17)
    card(slide, "WHAT WE WILL NOT FABRICATE", "Lead time for change, change-failure rate, and MTTR require real production deployment and incident history—not a hackathon dashboard.", Inches(6.83), Inches(2.0), Inches(5.85), Inches(2.45), ORANGE, 17)
    rect(slide, Inches(1.4), Inches(5.18), Inches(10.55), Inches(0.72), PANEL, True, PANEL_2)
    text_box(slide, "Roadmap: emit deployment + incident events into the observability platform to measure all four DORA metrics from real data.", Inches(1.75), Inches(5.42), Inches(9.85), Inches(0.24), 15, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 8)


def add_demo_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "Live demo: five minutes, one complete outcome")
    demo_steps = [
        ("01", "START", "Compose launches app + Prometheus + Grafana"),
        ("02", "READY", "/api/v1/health confirms service readiness"),
        ("03", "TRANSLATE", "A sign becomes Arabic text in the UI"),
        ("04", "ASSIST", "User corrects text and gets a concise reply"),
        ("05", "PROVE", "Grafana and GitHub Actions show operational evidence"),
    ]
    for index, (num, title, detail) in enumerate(demo_steps):
        y = Inches(1.68 + index * 0.83)
        rect(slide, Inches(0.7), y, Inches(0.65), Inches(0.54), BLUE, True, BLUE)
        text_box(slide, num, Inches(0.7), y + Inches(0.17), Inches(0.65), Inches(0.17), 10, WHITE, True, PP_ALIGN.CENTER)
        text_box(slide, title, Inches(1.62), y + Inches(0.11), Inches(1.4), Inches(0.24), 13, CYAN, True)
        text_box(slide, detail, Inches(3.02), y + Inches(0.11), Inches(7.6), Inches(0.24), 14, WHITE)
    card(slide, "BUSINESS VALUE", "A reusable blueprint for accessibility AI services that need operational, security, and delivery discipline.", Inches(10.05), Inches(2.25), Inches(2.35), Inches(2.45), GREEN, 15)
    footer(slide, 9)


def add_win_slide():
    slide = prs.slides.add_slide(BLANK)
    header(slide, "Why Team Takamol should win")
    cards = [
        ("INNOVATION", "Accessibility AI combined with deployable DevOps engineering.", CYAN),
        ("PRACTICAL IMPACT", "A real communication workflow for deaf customer-service users.", GREEN),
        ("COMPLETENESS", "Secure runtime, free-tier control, secrets, CI gates, and observability.", ORANGE),
        ("HONEST ENGINEERING", "Clear Gemini boundary and DORA limits—no inflated claims.", RED),
    ]
    for idx, (title, body, accent) in enumerate(cards):
        x = Inches(0.65 + (idx % 2) * 6.1)
        y = Inches(1.88 + (idx // 2) * 1.73)
        card(slide, title, body, x, y, Inches(5.55), Inches(1.35), accent, 15)
    rect(slide, Inches(1.38), Inches(5.55), Inches(10.6), Inches(0.75), PANEL, True, PANEL_2)
    text_box(slide, "We are not asking you to trust a slide. We are showing a running, monitored, tested, and reproducible service.", Inches(1.72), Inches(5.79), Inches(9.9), Inches(0.25), 16, WHITE, True, PP_ALIGN.CENTER)
    footer(slide, 10)


def add_thank_you_slide():
    slide = prs.slides.add_slide(BLANK)
    background(slide)
    rect(slide, Inches(0.65), Inches(1.05), Inches(1.35), Inches(0.1), CYAN)
    text_box(slide, "THANK YOU", Inches(0.65), Inches(1.45), Inches(4.0), Inches(0.55), 31, CYAN, True)
    text_box(slide, "Secure-AirGap-AI", Inches(0.65), Inches(2.12), Inches(7.4), Inches(0.7), 38, WHITE, True)
    text_box(slide, "Local-first accessibility AI with controlled Gemini egress", Inches(0.65), Inches(2.98), Inches(8.2), Inches(0.36), 20, MUTED)
    card(slide, "QUESTIONS?", "Team Takamol\nDevOpsDays Cairo 2026", Inches(0.65), Inches(4.35), Inches(4.1), Inches(1.4), GREEN, 16)
    card(slide, "PROJECT", "github.com/eltaweelactuary/Secure-AirGap-AI", Inches(7.65), Inches(4.35), Inches(4.65), Inches(1.4), CYAN, 14)
    text_box(slide, "Accessibility · Operational excellence · Responsible AI", Inches(0.65), Inches(6.5), Inches(8.0), Inches(0.28), 13, WHITE, True)


def build():
    add_title_slide()
    add_problem_slide()
    add_journey_slide()
    add_architecture_slide()
    add_free_tier_slide()
    add_devsecops_slide()
    add_observability_slide()
    add_dora_slide()
    add_demo_slide()
    add_win_slide()
    add_thank_you_slide()
    prs.save(OUTPUT)
    print(f"Created {OUTPUT}")


if __name__ == "__main__":
    build()
