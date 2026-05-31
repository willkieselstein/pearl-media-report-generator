from flask import Flask, render_template, request, send_file
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.utils import ImageReader
import os
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from reportlab.graphics.shapes import Drawing, Rect, String, Circle, Path
from reportlab.graphics import renderPDF
import io
from datetime import datetime

app = Flask(__name__)

PEARL_YELLOW = colors.HexColor('#F5C300')
PEARL_BLACK = colors.HexColor('#1A1A1A')
PEARL_GRAY = colors.HexColor('#6B6B6B')
PEARL_LIGHT = colors.HexColor('#F8F8F8')
PEARL_MID = colors.HexColor('#E8E8E8')
WHITE = colors.white

def draw_pearl_logo(canvas, x, y, height=32):
    """Draw the Pearl logo: yellow stylized P shape + gray PEARL wordmark"""
    # The P shape: a rounded top-right, open bottom-left shape
    # We'll approximate with bezier curves
    w = height * 0.72  # width of the P mark
    h = height

    canvas.saveState()
    canvas.translate(x, y)

    # Outer yellow shape (the full P rounded blob)
    p = canvas.beginPath()
    # Start bottom-left inner notch, go clockwise around outer shape
    p.moveTo(0, 0)
    p.lineTo(0, h)
    # Top curve (rounded top-right)
    p.curveTo(0, h, w * 0.5, h, w * 0.85, h * 0.75)
    p.curveTo(w * 1.1, h * 0.55, w * 1.0, h * 0.15, w * 0.6, h * 0.05)
    p.lineTo(w * 0.38, 0)
    p.close()
    canvas.setFillColor(PEARL_YELLOW)
    canvas.drawPath(p, fill=1, stroke=0)

    # White inner cutout (the counter of the P — right side indent)
    p2 = canvas.beginPath()
    p2.moveTo(w * 0.28, h * 0.18)
    p2.lineTo(w * 0.28, h * 0.82)
    p2.curveTo(w * 0.28, h * 0.82, w * 0.75, h * 0.82, w * 0.75, h * 0.55)
    p2.curveTo(w * 0.75, h * 0.3, w * 0.28, h * 0.18, w * 0.28, h * 0.18)
    p2.close()
    canvas.setFillColor(WHITE)
    canvas.drawPath(p2, fill=1, stroke=0)

    # White vertical bar (stem of P, left side)
    canvas.setFillColor(WHITE)
    canvas.rect(w * 0.04, h * 0.18, w * 0.18, h * 0.64, fill=1, stroke=0)

    canvas.restoreState()

    # PEARL wordmark in gray, to the right of the mark
    gap = height * 0.22
    canvas.setFillColor(PEARL_GRAY)
    canvas.setFont('Helvetica-Bold', height * 0.62)
    canvas.drawString(x + w + gap, y + height * 0.18, 'PEARL')


def generate_pdf(data):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.6*inch,
        leftMargin=0.6*inch,
        topMargin=0.55*inch,
        bottomMargin=0.6*inch
    )

    # --- Calculations ---
    spots = float(data['ad_spots'])
    contracted_plays_per_day = float(data['guaranteed_plays_per_day'])
    num_days = (data['end_date'] - data['start_date']).days + 1
    base_impressions = float(data['contracted_impressions'])

    total_contracted_plays = contracted_plays_per_day * num_days * spots
    num_weeks = num_days / 7
    total_contracted_impressions = base_impressions * num_weeks * spots
    total_delivered_plays = float(data['delivered_plays'])
    delivery_pct = total_delivered_plays / total_contracted_plays if total_contracted_plays else 0
    total_delivered_impressions = delivery_pct * total_contracted_impressions
    net_plays = total_delivered_plays - total_contracted_plays
    net_impressions = total_delivered_impressions - total_contracted_impressions

    def fmt_num(n):
        return f"{int(round(n)):,}"

    def fmt_pct(p):
        return f"{round(p * 100)}%"

    def fmt_date(d):
        return d.strftime('%m/%d/%Y')

    story = []
    styles = getSampleStyleSheet()

    # --- HEADER SECTION ---
    def header_section(canvas, doc):
        canvas.saveState()
        # Top white bar - snug around logo
        bar_h = 0.72*inch
        canvas.setFillColor(WHITE)
        canvas.rect(0, letter[1] - bar_h, letter[0], bar_h, fill=1, stroke=0)
        # Yellow accent line below bar
        canvas.setFillColor(PEARL_YELLOW)
        canvas.rect(0, letter[1] - bar_h - 0.035*inch, letter[0], 0.035*inch, fill=1, stroke=0)

        # Pearl logo - fills the bar edge to edge vertically
        logo_path = os.path.join(os.path.dirname(__file__), 'pearl_logo_cropped.png')
        logo_h = bar_h * 0.92
        logo_w = logo_h * (906/315)
        logo_y = letter[1] - bar_h + (bar_h - logo_h) / 2
        canvas.drawImage(logo_path, 0.3*inch, logo_y, width=logo_w, height=logo_h, mask='auto')

        # Right side: report label, vertically centered in bar
        canvas.setFillColor(PEARL_BLACK)
        canvas.setFont('Helvetica-Bold', 13)
        canvas.drawRightString(letter[0] - 0.5*inch, letter[1] - bar_h*0.48, 'CAMPAIGN DELIVERY REPORT')
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(PEARL_GRAY)
        canvas.drawRightString(letter[0] - 0.5*inch, letter[1] - bar_h*0.72, datetime.now().strftime('%B %d, %Y').replace(' 0', ' '))

        # Footer
        canvas.setFillColor(PEARL_BLACK)
        canvas.rect(0, 0, letter[0], 0.3*inch, fill=1, stroke=0)
        canvas.setFillColor(PEARL_YELLOW)
        canvas.rect(0, 0.3*inch, letter[0], 0.025*inch, fill=1, stroke=0)
        canvas.setFillColor(WHITE)
        canvas.setFont('Helvetica', 7)
        canvas.drawCentredString(letter[0]/2, 0.1*inch, 'Pearl Media  •  Confidential Campaign Report')
        canvas.restoreState()

    # --- Campaign title block: campaign name on top, venue name below ---
    campaign_style = ParagraphStyle('campaign', fontName='Helvetica-Bold', fontSize=22, textColor=PEARL_BLACK, spaceAfter=6, leading=26)
    venue_style = ParagraphStyle('venue', fontName='Helvetica-Bold', fontSize=15, textColor=PEARL_BLACK, spaceAfter=6)

    story.append(Spacer(1, 0.18*inch))
    story.append(Paragraph(f'"{data["campaign_name"]}"', campaign_style))
    story.append(Spacer(1, 0.04*inch))
    story.append(Paragraph(f'{data["venue_name"]} Campaign Report  •  {fmt_date(data["start_date"])} – {fmt_date(data["end_date"])}', venue_style))
    story.append(HRFlowable(width="100%", thickness=2, color=PEARL_YELLOW, spaceAfter=16))

    # --- SUMMARY KPI BOXES ---
    kpi_label = ParagraphStyle('kpilabel', fontName='Helvetica', fontSize=7.5, textColor=PEARL_GRAY, alignment=TA_CENTER)
    kpi_value = ParagraphStyle('kpival', fontName='Helvetica-Bold', fontSize=18, textColor=PEARL_BLACK, alignment=TA_CENTER)

    pct_color = colors.HexColor('#2E7D32') if delivery_pct >= 1.0 else colors.HexColor('#C62828')
    pct_style = ParagraphStyle('pctval', fontName='Helvetica-Bold', fontSize=18, textColor=pct_color, alignment=TA_CENTER)

    def make_kpi_cell(items):
        return [Spacer(1, 6)] + items + [Spacer(1, 6)]

    kpi_table_data = [[
        make_kpi_cell([Paragraph('CONTRACTED PLAYS', kpi_label), Paragraph(fmt_num(total_contracted_plays), kpi_value)]),
        make_kpi_cell([Paragraph('DELIVERED PLAYS', kpi_label), Paragraph(fmt_num(total_delivered_plays), kpi_value)]),
        make_kpi_cell([Paragraph('% DELIVERY', kpi_label), Paragraph(fmt_pct(delivery_pct), pct_style)]),
        make_kpi_cell([Paragraph('NET IMPRESSIONS', kpi_label), Paragraph(f"{'+' if net_impressions >= 0 else ''}{fmt_num(net_impressions)}", kpi_value)]),
    ]]

    kpi_table = Table(kpi_table_data, colWidths=[1.7*inch]*4)
    kpi_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), PEARL_LIGHT),
        ('BACKGROUND', (2,0), (2,0), colors.HexColor('#F0FFF0') if delivery_pct >= 1.0 else colors.HexColor('#FFF0F0')),
        ('BOX', (0,0), (0,0), 1, PEARL_MID),
        ('BOX', (1,0), (1,0), 1, PEARL_MID),
        ('BOX', (2,0), (2,0), 1, colors.HexColor('#A5D6A7') if delivery_pct >= 1.0 else colors.HexColor('#EF9A9A')),
        ('BOX', (3,0), (3,0), 1, PEARL_MID),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
    ]))
    story.append(kpi_table)
    story.append(Spacer(1, 0.2*inch))

    # --- SECTION HEADER HELPER ---
    def section_header(title, subtitle):
        header_style = ParagraphStyle('sh', fontName='Helvetica-Bold', fontSize=10, textColor=WHITE)
        sub_style = ParagraphStyle('ss', fontName='Helvetica', fontSize=7.5, textColor=PEARL_YELLOW)
        t = Table([[Paragraph(title, header_style), Paragraph(subtitle, sub_style)]], colWidths=[3.5*inch, 4*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), PEARL_BLACK),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
            ('RIGHTPADDING', (0,0), (-1,-1), 10),
            ('TOPPADDING', (0,0), (-1,-1), 7),
            ('BOTTOMPADDING', (0,0), (-1,-1), 7),
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('ALIGN', (1,0), (1,0), 'RIGHT'),
        ]))
        return t

    def detail_row(label, value, shade=False):
        ls = ParagraphStyle('dl', fontName='Helvetica', fontSize=11, textColor=PEARL_BLACK)
        vs = ParagraphStyle('dv', fontName='Helvetica-Bold', fontSize=11, textColor=PEARL_BLACK, alignment=TA_RIGHT)
        t = Table([[Paragraph(label, ls), Paragraph(str(value), vs)]], colWidths=[5*inch, 2.5*inch])
        bg = colors.HexColor('#F5F5F5') if shade else WHITE
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), bg),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
            ('RIGHTPADDING', (0,0), (-1,-1), 10),
            ('TOPPADDING', (0,0), (-1,-1), 6),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('LINEBELOW', (0,0), (-1,-1), 0.5, PEARL_MID),
        ]))
        return t

    fmt_spots = int(spots) if spots == int(spots) else spots

    # --- CONTRACT DETAILS ---
    story.append(section_header('CONTRACT DETAILS', 'Purchased'))
    story.append(detail_row('Start Date', fmt_date(data['start_date']), False))
    story.append(detail_row('End Date', fmt_date(data['end_date']), True))
    story.append(detail_row('Total # of Ad Spots', fmt_spots, False))
    story.append(detail_row('Total Contracted Network Plays', fmt_num(total_contracted_plays), True))
    story.append(detail_row('Total Contracted Impressions', fmt_num(total_contracted_impressions), False))
    story.append(Spacer(1, 0.18*inch))

    # --- CAMPAIGN DELIVERY ---
    story.append(section_header('CAMPAIGN DELIVERY', 'Delivered'))
    story.append(detail_row('Start Date', fmt_date(data['delivered_start_date']), False))
    story.append(detail_row('End Date', fmt_date(data['delivered_end_date']), True))
    story.append(detail_row('Total # of Ad Spots', fmt_spots, False))
    story.append(detail_row('Total Delivered Network Plays', fmt_num(total_delivered_plays), True))
    story.append(detail_row('Total Delivered Impressions', fmt_num(total_delivered_impressions), False))
    story.append(Spacer(1, 0.18*inch))

    # --- NET DELIVERY ---
    net_color = colors.HexColor('#1B5E20') if net_plays >= 0 else colors.HexColor('#B71C1C')
    net_bg = colors.HexColor('#E8F5E9') if net_plays >= 0 else colors.HexColor('#FFEBEE')

    story.append(section_header('NET DELIVERY', ''))

    def net_row(label, value, shade=False, highlight=False):
        ls = ParagraphStyle('nl', fontName='Helvetica', fontSize=11, textColor=PEARL_BLACK)
        color = net_color if highlight else PEARL_BLACK
        vs = ParagraphStyle('nv', fontName='Helvetica-Bold', fontSize=11, textColor=color, alignment=TA_RIGHT)
        bg = net_bg if highlight else (colors.HexColor('#F5F5F5') if shade else WHITE)
        t = Table([[Paragraph(label, ls), Paragraph(str(value), vs)]], colWidths=[5*inch, 2.5*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,-1), bg),
            ('LEFTPADDING', (0,0), (-1,-1), 10),
            ('RIGHTPADDING', (0,0), (-1,-1), 10),
            ('TOPPADDING', (0,0), (-1,-1), 6),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('LINEBELOW', (0,0), (-1,-1), 0.5, PEARL_MID),
        ]))
        return t

    net_plays_str = f"{'+' if net_plays >= 0 else ''}{fmt_num(net_plays)}"
    net_imp_str = f"{'+' if net_impressions >= 0 else ''}{fmt_num(net_impressions)}"

    story.append(net_row('Net Plays (+/-)', net_plays_str, False, True))
    story.append(net_row('% Delivery', fmt_pct(delivery_pct), True, True))
    story.append(net_row('Net Impressions (+/-)', net_imp_str, False, True))

    doc.build(story, onFirstPage=header_section, onLaterPages=header_section)
    buffer.seek(0)
    return buffer


import json

VENUES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'venues.json')

def load_venues():
    with open(VENUES_FILE, 'r') as f:
        return json.load(f)

def save_venues(venues):
    with open(VENUES_FILE, 'w') as f:
        json.dump(venues, f, indent=2)

@app.route('/', methods=['GET'])
def index():
    venues = load_venues()
    return render_template('index.html', venues=venues)

@app.route('/venues', methods=['GET'])
def venues_page():
    venues = load_venues()
    return render_template('venues.html', venues=venues)

@app.route('/venues/add', methods=['POST'])
def add_venue():
    venues = load_venues()
    venues.append({
        'name': request.form['name'],
        'full_name': request.form['full_name'],
        'plays_per_day': float(request.form['plays_per_day']),
        'impressions': float(request.form['impressions'].replace(',', ''))
    })
    venues.sort(key=lambda v: v['name'])
    save_venues(venues)
    return ('', 204)

@app.route('/venues/update', methods=['POST'])
def update_venue():
    venues = load_venues()
    idx = int(request.form['index'])
    venues[idx] = {
        'name': request.form['name'],
        'full_name': request.form['full_name'],
        'plays_per_day': float(request.form['plays_per_day']),
        'impressions': float(request.form['impressions'].replace(',', ''))
    }
    save_venues(venues)
    return ('', 204)

@app.route('/venues/delete', methods=['POST'])
def delete_venue():
    venues = load_venues()
    idx = int(request.form['index'])
    venues.pop(idx)
    save_venues(venues)
    return ('', 204)

@app.route('/venues/data', methods=['GET'])
def venues_data():
    return json.dumps(load_venues())

@app.route('/generate', methods=['POST'])
def generate():
    try:
        start = datetime.strptime(request.form['start_date'], '%Y-%m-%d')
        end = datetime.strptime(request.form['end_date'], '%Y-%m-%d')

        delivered_start = datetime.strptime(request.form['delivered_start_date'], '%Y-%m-%d')
        delivered_end = datetime.strptime(request.form['delivered_end_date'], '%Y-%m-%d')

        data = {
            'campaign_name': request.form['campaign_name'],
            'venue_name': request.form['venue_full_name'],
            'start_date': start,
            'end_date': end,
            'delivered_start_date': delivered_start,
            'delivered_end_date': delivered_end,
            'ad_spots': float(request.form['ad_spots']),
            'guaranteed_plays_per_day': float(request.form['guaranteed_plays_per_day']),
            'contracted_impressions': float(request.form['contracted_impressions'].replace(',', '')),
            'delivered_plays': float(request.form['delivered_plays'].replace(',', '')),
        }

        pdf_buffer = generate_pdf(data)
        filename = f"Pearl_Report_{data['venue_name'].replace(' ', '_')}_{start.strftime('%Y%m%d')}.pdf"
        return send_file(pdf_buffer, as_attachment=True, download_name=filename, mimetype='application/pdf')

    except Exception as e:
        return f"Error generating report: {str(e)}", 400


if __name__ == '__main__':
    app.run(debug=True)
