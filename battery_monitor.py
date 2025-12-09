# battery_monitor.py
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from langchain_community.document_loaders import BSHTMLLoader
from langchain_cerebras import ChatCerebras
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from dotenv import load_dotenv
import subprocess
import os
from datetime import datetime
from pathlib import Path
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from bs4 import BeautifulSoup
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.image import MIMEImage
from email.mime.base import MIMEBase
from email import encoders
import plotly.io as pio
import markdown 
from config import llm

load_dotenv()

app = FastAPI()


def parse_battery_metrics(report_path):
    """Extract battery capacity metrics from HTML report"""
    with open(report_path, 'r', encoding='utf-8') as f:
        content = f.read()
        soup = BeautifulSoup(content, 'html.parser')
    
    text = soup.get_text()
    
    # Find DESIGN CAPACITY
    design_match = re.search(r'DESIGN CAPACITY[:\s]+(\d+[\d,]*)\s*mWh', text, re.IGNORECASE)
    design_capacity = int(design_match.group(1).replace(',', '')) if design_match else 90006
    
    # Find FULL CHARGE CAPACITY
    full_match = re.search(r'FULL CHARGE CAPACITY[:\s]+(\d+[\d,]*)\s*mWh', text, re.IGNORECASE)
    full_charge_capacity = int(full_match.group(1).replace(',', '')) if full_match else 68721
    
    return {
        'design_capacity': design_capacity,
        'full_charge_capacity': full_charge_capacity
    }


def create_battery_visualizations(report_path):
    """Create interactive battery health charts"""
    
    metrics = parse_battery_metrics(report_path)
    design_capacity = metrics['design_capacity']
    full_charge_capacity = metrics['full_charge_capacity']
    health_percentage = (full_charge_capacity / design_capacity) * 100
    degradation = 100 - health_percentage
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=(
            'Battery Health Gauge',
            'Capacity Comparison',
            'Health vs Degradation',
            'Capacity Status'
        ),
        specs=[
            [{'type': 'indicator'}, {'type': 'bar'}],
            [{'type': 'pie'}, {'type': 'bar'}]
        ],
        vertical_spacing=0.15,
        horizontal_spacing=0.12
    )
    
    # 1. Battery Health Gauge
    fig.add_trace(
        go.Indicator(
            mode="gauge+number+delta",
            value=health_percentage,
            domain={'x': [0, 1], 'y': [0, 1]},
            title={'text': "Battery Health %"},
            delta={'reference': 100, 'decreasing': {'color': 'red'}},
            gauge={
                'axis': {'range': [None, 100]},
                'bar': {'color': "darkblue"},
                'steps': [
                    {'range': [0, 60], 'color': "rgba(255, 99, 71, 0.3)"},
                    {'range': [60, 80], 'color': "rgba(255, 255, 0, 0.3)"},
                    {'range': [80, 100], 'color': "rgba(144, 238, 144, 0.3)"}
                ],
                'threshold': {
                    'line': {'color': "red", 'width': 4},
                    'thickness': 0.75,
                    'value': 80
                }
            }
        ),
        row=1, col=1
    )
    
    # 2. Capacity Bar Chart
    fig.add_trace(
        go.Bar(
            x=['Design Capacity', 'Current Full Charge'],
            y=[design_capacity, full_charge_capacity],
            text=[f'{design_capacity:,} mWh', f'{full_charge_capacity:,} mWh'],
            textposition='auto',
            marker=dict(
                color=['#2E86AB', '#A23B72'],
                line=dict(color='white', width=2)
            ),
            showlegend=False
        ),
        row=1, col=2
    )
    
    # 3. Health vs Degradation Pie Chart
    fig.add_trace(
        go.Pie(
            labels=['Healthy', 'Degraded'],
            values=[health_percentage, degradation],
            hole=0.4,
            marker=dict(colors=['#2ecc71', '#e74c3c']),
            textinfo='label+percent',
            textfont=dict(size=14)
        ),
        row=2, col=1
    )
    
    # 4. Capacity Loss Bar
    capacity_lost = design_capacity - full_charge_capacity
    fig.add_trace(
        go.Bar(
            x=['Remaining', 'Lost'],
            y=[full_charge_capacity, capacity_lost],
            text=[f'{full_charge_capacity:,} mWh', f'{capacity_lost:,} mWh'],
            textposition='auto',
            marker=dict(
                color=['#27ae60', '#c0392b'],
                line=dict(color='white', width=2)
            ),
            showlegend=False
        ),
        row=2, col=2
    )
    
    # Update layout
    fig.update_layout(
        height=800,
        showlegend=False,
        title_text=f"Battery Health Report Dashboard - {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        title_font_size=20,
        template='plotly_white',
        font=dict(size=12)
    )
    
    fig.update_yaxes(title_text="Capacity (mWh)", row=1, col=2)
    fig.update_yaxes(title_text="Capacity (mWh)", row=2, col=2)
    
    return fig


def send_email_with_report(summary: str, image_path: str, recipient_email: str):
    """Send email with battery report summary and visualization image"""
    
    sender_email = os.getenv("SENDER_EMAIL")
    sender_password = os.getenv("SENDER_PASSWORD")
    
    # Convert markdown to HTML
    md = markdown.Markdown(extensions=['nl2br', 'sane_lists', 'extra'])
    summary_html = md.convert(summary)
    
    # Create message
    msg = MIMEMultipart('related')
    msg['From'] = sender_email
    msg['To'] = recipient_email
    msg['Subject'] = f'🔋 Battery Health Report - {datetime.now().strftime("%Y-%m-%d")}'
    
    # Create HTML body with embedded image and rendered markdown
    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
                line-height: 1.6;
                color: #333;
                margin: 0;
                padding: 0;
                background-color: #f5f5f5;
            }}
            .container {{
                max-width: 800px;
                margin: 0 auto;
                background-color: white;
            }}
            .header {{
                background: linear-gradient(135deg, #2E86AB 0%, #1e5a7a 100%);
                color: white;
                padding: 30px 20px;
                text-align: center;
            }}
            .header h1 {{
                margin: 0;
                font-size: 28px;
                font-weight: 600;
            }}
            .header p {{
                margin: 10px 0 0 0;
                opacity: 0.9;
                font-size: 14px;
            }}
            .content {{
                padding: 30px 20px;
            }}
            .summary {{
                background-color: #f8f9fa;
                padding: 20px;
                border-radius: 8px;
                border-left: 4px solid #2E86AB;
                margin: 20px 0;
            }}
            .summary h1, .summary h2, .summary h3 {{
                color: #2E86AB;
                margin-top: 0;
            }}
            .summary ol, .summary ul {{
                margin: 10px 0;
                padding-left: 25px;
            }}
            .summary li {{
                margin: 8px 0;
            }}
            .summary strong {{
                color: #1e5a7a;
            }}
            .summary code {{
                background-color: #e9ecef;
                padding: 2px 6px;
                border-radius: 3px;
                font-family: 'Courier New', monospace;
                font-size: 0.9em;
            }}
            .dashboard-section {{
                margin: 30px 0;
            }}
            .dashboard-section h2 {{
                color: #2E86AB;
                font-size: 20px;
                margin-bottom: 15px;
                border-bottom: 2px solid #2E86AB;
                padding-bottom: 10px;
            }}
            img {{
                max-width: 100%;
                height: auto;
                border-radius: 8px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
                margin: 15px 0;
            }}
            .footer {{
                text-align: center;
                color: #6c757d;
                font-size: 12px;
                padding: 20px;
                border-top: 1px solid #dee2e6;
                background-color: #f8f9fa;
            }}
            .footer p {{
                margin: 5px 0;
            }}
            .badge {{
                display: inline-block;
                padding: 4px 8px;
                background-color: #2E86AB;
                color: white;
                border-radius: 4px;
                font-size: 11px;
                font-weight: 600;
                text-transform: uppercase;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🔋 Battery Health Report</h1>
                <p>{datetime.now().strftime("%B %d, %Y at %I:%M %p IST")}</p>
            </div>
            <div class="content">
                <h2 style="color: #2E86AB; font-size: 22px;">Analysis Summary</h2>
                <div class="summary">
                    {summary_html}
                </div>
                <div class="dashboard-section">
                    <h2>📊 Visual Dashboard</h2>
                    <img src="cid:battery_dashboard" alt="Battery Health Dashboard">
                </div>
            </div>
            <div class="footer">
                <p><span class="badge">Automated Report</span></p>
                <p>Generated by Battery Health Monitor</p>
                <p>Powered by <strong>Cerebras AI</strong> & <strong>LangChain</strong></p>
            </div>
        </div>
    </body>
    </html>
    """
    
    # Attach HTML body
    msg.attach(MIMEText(html_body, 'html'))
    
    # Attach image
    with open(image_path, 'rb') as f:
        img_data = f.read()
        image = MIMEImage(img_data)
        image.add_header('Content-ID', '<battery_dashboard>')
        image.add_header('Content-Disposition', 'inline', filename='battery_dashboard.png')
        msg.attach(image)
    
    # Send email
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(sender_email, sender_password)
            server.send_message(msg)
        print(f"✅ Email sent successfully to {recipient_email}")
        return True
    except Exception as e:
        print(f"❌ Failed to send email: {str(e)}")
        return False


@app.post("/battery-health-check")
async def check_battery_health(send_email: bool = True, recipient: str = None):
    try:
        # Generate battery report
        temp_dir = Path("C:/temp")
        temp_dir.mkdir(exist_ok=True)
        
        report_filename = f"battery-report-{datetime.now().strftime('%Y%m%d')}.html"
        report_path = temp_dir / report_filename
        
        result = subprocess.run(
            ["powercfg", "/batteryreport", "/output", str(report_path)],
            shell=True,
            capture_output=True,
            text=True
        )
        
        if not report_path.exists():
            return {
                "status": "error",
                "message": f"Battery report not generated. {result.stderr}"
            }
        
        # Load and analyze with LangChain + Cerebras
        loader = BSHTMLLoader(str(report_path))
        docs = loader.load()
        battery_data = docs[0].page_content
    
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a battery health analyst. Analyze the Windows battery report and provide a direct, concise summary.

Do NOT include any thinking process, reasoning, or <think> tags. Provide only the final analysis.

Your response must include:
1. Current health percentage (based on Design vs Full Charge Capacity)
2. Battery degradation assessment with specific numbers
3. Practical, actionable recommendations for prolonging battery life

Use proper markdown formatting:
- Use **bold** for important values
- Use numbered lists for structured information
- Keep it under 200 words
- Be direct and professional"""),
            ("user", "{battery_data}")
        ])
        
        chain = prompt | llm | StrOutputParser()
        summary = chain.invoke({"battery_data": battery_data})
        
        # Create visualizations
        fig = create_battery_visualizations(report_path)
        
        # Save outputs
        output_dir = Path("C:/battery-reports")
        output_dir.mkdir(exist_ok=True)
        
        # Save visualization as HTML
        viz_path = output_dir / f"visualization-{datetime.now().strftime('%Y%m%d-%H%M%S')}.html"
        fig.write_html(str(viz_path))
        
        # Save visualization as image (PNG for email)
        img_path = output_dir / f"dashboard-{datetime.now().strftime('%Y%m%d-%H%M%S')}.png"
        pio.write_image(fig, str(img_path), width=1400, height=800, scale=2)
        
        # Save summary
        summary_path = output_dir / f"summary-{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(f"Battery Health Report - {datetime.now()}\n")
            f.write("=" * 60 + "\n\n")
            f.write(summary)
        
        # Send email if requested
        email_sent = False
        if send_email:
            recipient_email = recipient or os.getenv("RECIPIENT_EMAIL")
            if recipient_email:
                email_sent = send_email_with_report(summary, str(img_path), recipient_email)
        
        return {
            "status": "success",
            "summary": summary,
            "report_path": str(report_path),
            "visualization_path": str(viz_path),
            "image_path": str(img_path),
            "summary_path": str(summary_path),
            "email_sent": email_sent,
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        import traceback
        return {
            "status": "error",
            "message": str(e),
            "traceback": traceback.format_exc()
        }


@app.get("/battery-dashboard", response_class=HTMLResponse)
async def get_dashboard():
    """Serve the latest battery visualization"""
    viz_dir = Path("C:/battery-reports")
    viz_files = sorted(viz_dir.glob("visualization-*.html"))
    
    if not viz_files:
        return "<h1>No visualizations available yet. Run POST /battery-health-check first.</h1>"
    
    latest_viz = viz_files[-1]
    return latest_viz.read_text(encoding='utf-8')


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)