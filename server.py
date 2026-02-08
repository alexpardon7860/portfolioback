from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List
import uuid
from datetime import datetime, timezone
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore MongoDB's _id field
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StatusCheckCreate(BaseModel):
    client_name: str

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Hello World"}

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.model_dump()
    status_obj = StatusCheck(**status_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = status_obj.model_dump()
    doc['timestamp'] = doc['timestamp'].isoformat()
    
    _ = await db.status_checks.insert_one(doc)
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    # Exclude MongoDB's _id field from the query results
    status_checks = await db.status_checks.find({}, {"_id": 0}).to_list(1000)
    
    # Convert ISO string timestamps back to datetime objects
    for check in status_checks:
        if isinstance(check['timestamp'], str):
            check['timestamp'] = datetime.fromisoformat(check['timestamp'])
    
    return status_checks

# Contact Form Model
class ContactForm(BaseModel):
    name: str
    email: EmailStr
    subject: str
    message: str

# Email sending function
async def send_email_via_zoho(to_email: str, subject: str, body: str, is_html: bool = False):
    """Send email using Zoho SMTP"""
    smtp_server = os.environ.get('ZOHO_SMTP_SERVER', 'smtp.zoho.com')
    smtp_port = int(os.environ.get('ZOHO_SMTP_PORT', '587'))
    smtp_username = os.environ['ZOHO_SMTP_USERNAME']
    smtp_password = os.environ['ZOHO_SMTP_PASSWORD']
    from_email = os.environ.get('ZOHO_FROM_EMAIL', smtp_username)
    
    message = MIMEMultipart('alternative')
    message['Subject'] = subject
    message['From'] = from_email
    message['To'] = to_email
    
    if is_html:
        part = MIMEText(body, 'html')
    else:
        part = MIMEText(body, 'plain')
    
    message.attach(part)
    
    try:
        await aiosmtplib.send(
            message,
            hostname=smtp_server,
            port=smtp_port,
            username=smtp_username,
            password=smtp_password,
            start_tls=True,
        )
        logger.info(f"Email sent successfully to {to_email}")
    except Exception as e:
        logger.error(f"Failed to send email: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to send email: {str(e)}")

@api_router.post("/contact")
async def send_contact_email(form_data: ContactForm):
    """Handle contact form submission and send email"""
    
    # Email to you (the website owner)
    email_subject = f"New Contact Form Submission: {form_data.subject}"
    email_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px; background-color: #f4f4f4; border-radius: 10px;">
                <h2 style="color: #0891b2; border-bottom: 2px solid #0891b2; padding-bottom: 10px;">
                    New Contact Form Submission
                </h2>
                
                <div style="background-color: white; padding: 20px; border-radius: 8px; margin-top: 20px;">
                    <p style="margin: 10px 0;"><strong style="color: #0891b2;">Name:</strong> {form_data.name}</p>
                    <p style="margin: 10px 0;"><strong style="color: #0891b2;">Email:</strong> {form_data.email}</p>
                    <p style="margin: 10px 0;"><strong style="color: #0891b2;">Subject:</strong> {form_data.subject}</p>
                    
                    <div style="margin-top: 20px; padding-top: 20px; border-top: 1px solid #e5e7eb;">
                        <strong style="color: #0891b2;">Message:</strong>
                        <p style="margin-top: 10px; white-space: pre-wrap;">{form_data.message}</p>
                    </div>
                </div>
                
                <p style="margin-top: 20px; font-size: 12px; color: #666; text-align: center;">
                    This email was sent from your portfolio contact form
                </p>
            </div>
        </body>
    </html>
    """
    
    # Send email to yourself
    notification_email = os.environ.get('NOTIFICATION_EMAIL', os.environ['ZOHO_SMTP_USERNAME'])
    await send_email_via_zoho(notification_email, email_subject, email_body, is_html=True)
    
    # Optional: Send confirmation email to the user
    try:
        confirmation_subject = "Thank you for contacting me!"
        confirmation_body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px; background-color: #f4f4f4; border-radius: 10px;">
                    <h2 style="color: #0891b2; border-bottom: 2px solid #0891b2; padding-bottom: 10px;">
                        Thank You for Reaching Out!
                    </h2>
                    
                    <div style="background-color: white; padding: 20px; border-radius: 8px; margin-top: 20px;">
                        <p>Hi {form_data.name},</p>
                        
                        <p>Thank you for contacting me! I've received your message and will get back to you as soon as possible.</p>
                        
                        <p style="margin-top: 20px;"><strong>Your message:</strong></p>
                        <div style="background-color: #f9fafb; padding: 15px; border-left: 4px solid #0891b2; margin-top: 10px;">
                            <p style="margin: 0; white-space: pre-wrap;">{form_data.message}</p>
                        </div>
                        
                        <p style="margin-top: 20px;">Best regards,<br>Praveen Garg</p>
                    </div>
                </div>
            </body>
        </html>
        """
        await send_email_via_zoho(form_data.email, confirmation_subject, confirmation_body, is_html=True)
    except Exception as e:
        logger.warning(f"Failed to send confirmation email to user: {str(e)}")
        # Don't fail the whole request if confirmation email fails
    
    return {"message": "Email sent successfully", "status": "success"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()