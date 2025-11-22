#!/usr/bin/env python3
"""
Wade.Technology Contact Form Backend API
Handles contact form submissions and newsletter signups
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

# Initialize FastAPI
app = FastAPI(
    title="Wade.Technology Contact API",
    description="API for handling contact forms and newsletter signups",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# SMTP Configuration (Migadu)
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.migadu.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "info@wade.technology")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "info@wade.technology")
RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL", "wade@wade.technology")

# Validate SMTP configuration
smtp_configured = bool(SMTP_PASSWORD)
if smtp_configured:
    logger.info("✅ SMTP configured successfully")
    logger.info(f"   Host: {SMTP_HOST}:{SMTP_PORT}")
    logger.info(f"   Username: {SMTP_USERNAME}")
else:
    logger.warning("⚠️ SMTP_PASSWORD not set - email functionality disabled")

# Database Configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:aspen_secure_password_dbf3ddf93b8ace05@aspen-postgres:5432/wade_contact"
)

# Create database engine
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Database Models
class ContactSubmission(Base):
    __tablename__ = "contact_submissions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False)
    subject = Column(String(500), nullable=False)
    message = Column(Text, nullable=False)
    submitted_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_address = Column(String(50), nullable=True)

class NewsletterSubscriber(Base):
    __tablename__ = "newsletter_subscribers"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    subscribed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_address = Column(String(50), nullable=True)
    active = Column(Integer, default=1, nullable=False)  # 1 = active, 0 = unsubscribed

class VisitorLog(Base):
    __tablename__ = "visitor_logs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    interests = Column(Text, nullable=True)  # JSON string of selected interests
    message = Column(Text, nullable=True)
    visited_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    ip_address = Column(String(50), nullable=True)

# Create tables
try:
    Base.metadata.create_all(bind=engine)
    logger.info("✅ Database tables created/verified successfully")
except Exception as e:
    logger.error(f"❌ Database error: {e}")

# Database dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Request models
class ContactFormRequest(BaseModel):
    name: str
    email: EmailStr
    subject: str
    message: str


class NewsletterSignupRequest(BaseModel):
    email: EmailStr


class VisitorLogRequest(BaseModel):
    name: str = None
    location: str = None
    interests: list = []
    message: str = None


# Email sending function
def send_email(subject: str, body_text: str, body_html: str, reply_to: str = None) -> bool:
    """
    Send email using SMTP (Migadu)

    Args:
        subject: Email subject
        body_text: Plain text body
        body_html: HTML body
        reply_to: Reply-to email address

    Returns:
        bool: True if successful, False otherwise
    """
    if not smtp_configured:
        logger.error("SMTP not configured - check SMTP_PASSWORD")
        return False

    try:
        # Create message
        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = SENDER_EMAIL
        message["To"] = RECIPIENT_EMAIL

        # Add reply-to if provided
        if reply_to:
            message["Reply-To"] = reply_to

        # Attach plain text and HTML versions
        part1 = MIMEText(body_text, "plain")
        part2 = MIMEText(body_html, "html")
        message.attach(part1)
        message.attach(part2)

        # Connect to SMTP server and send
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
            server.login(SMTP_USERNAME, SMTP_PASSWORD)
            server.send_message(message)

        logger.info(f"✅ Email sent successfully via SMTP to {RECIPIENT_EMAIL}")
        return True

    except Exception as e:
        logger.error(f"❌ SMTP error: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return False


# API Endpoints
@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "online",
        "service": "Wade.Technology Contact API",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
        "email_provider": "SMTP (Migadu)",
        "smtp_configured": smtp_configured,
        "smtp_host": SMTP_HOST,
        "smtp_port": SMTP_PORT,
        "sender_email": SENDER_EMAIL,
        "recipient_email": RECIPIENT_EMAIL
    }


@app.post("/api/contact")
async def submit_contact_form(request: ContactFormRequest):
    """
    Handle contact form submission

    Sends email to wade@wade.technology and saves to database
    """
    try:
        logger.info(f"📧 Contact form submission from: {request.email}")

        # Save to database
        db = SessionLocal()
        try:
            submission = ContactSubmission(
                name=request.name,
                email=request.email,
                subject=request.subject,
                message=request.message
            )
            db.add(submission)
            db.commit()
            logger.info(f"✅ Saved contact submission to database (ID: {submission.id})")
        except Exception as e:
            logger.error(f"❌ Database save error: {e}")
            db.rollback()
        finally:
            db.close()

        # Prepare email content
        subject = f"[Wade.Technology] Contact Form: {request.subject}"

        body_text = f"""
New contact form submission from Wade.Technology

From: {request.name}
Email: {request.email}
Subject: {request.subject}

Message:
{request.message}

---
Received: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        """

        body_html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #00D4FF 0%, #FF9500 100%); padding: 20px; border-radius: 5px 5px 0 0; }}
        .header h1 {{ color: white; margin: 0; font-size: 24px; }}
        .content {{ background: #f9f9f9; padding: 30px; border: 1px solid #ddd; border-radius: 0 0 5px 5px; }}
        .field {{ margin-bottom: 20px; }}
        .field-label {{ font-weight: bold; color: #00D4FF; margin-bottom: 5px; }}
        .field-value {{ padding: 10px; background: white; border-left: 3px solid #00D4FF; }}
        .footer {{ margin-top: 20px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 12px; color: #666; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📧 New Contact Form Submission</h1>
        </div>
        <div class="content">
            <div class="field">
                <div class="field-label">From:</div>
                <div class="field-value">{request.name}</div>
            </div>
            <div class="field">
                <div class="field-label">Email:</div>
                <div class="field-value"><a href="mailto:{request.email}">{request.email}</a></div>
            </div>
            <div class="field">
                <div class="field-label">Subject:</div>
                <div class="field-value">{request.subject}</div>
            </div>
            <div class="field">
                <div class="field-label">Message:</div>
                <div class="field-value">{request.message.replace(chr(10), '<br>')}</div>
            </div>
            <div class="footer">
                Received: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}<br>
                Wade.Technology Contact Form System
            </div>
        </div>
    </div>
</body>
</html>
        """

        # Send email with reply-to set to sender's email
        success = send_email(subject, body_text, body_html, reply_to=request.email)

        if success:
            return {
                "success": True,
                "message": "Message sent successfully"
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to send email")

    except Exception as e:
        logger.error(f"❌ Error processing contact form: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/newsletter")
async def newsletter_signup(request: NewsletterSignupRequest):
    """
    Handle newsletter signup

    Sends notification to wade@wade.technology and confirmation to subscriber
    """
    try:
        logger.info(f"📬 Newsletter signup: {request.email}")

        # Save to database
        db = SessionLocal()
        subscriber_id = None
        try:
            # Check if email already exists
            existing = db.query(NewsletterSubscriber).filter(
                NewsletterSubscriber.email == request.email
            ).first()

            if existing:
                if existing.active == 0:
                    # Reactivate if previously unsubscribed
                    existing.active = 1
                    existing.subscribed_at = datetime.utcnow()
                    db.commit()
                    subscriber_id = existing.id
                    logger.info(f"✅ Reactivated newsletter subscriber: {request.email} (ID: {subscriber_id})")
                else:
                    subscriber_id = existing.id
                    logger.info(f"ℹ️ Email already subscribed: {request.email} (ID: {subscriber_id})")
            else:
                # New subscriber
                subscriber = NewsletterSubscriber(email=request.email)
                db.add(subscriber)
                db.commit()
                subscriber_id = subscriber.id
                logger.info(f"✅ Saved newsletter subscriber to database (ID: {subscriber_id})")
        except Exception as e:
            logger.error(f"❌ Database save error: {e}")
            db.rollback()
        finally:
            db.close()

        # Send notification to Wade
        notification_subject = f"[Wade.Technology] New Newsletter Signup: {request.email}"
        notification_text = f"""
New newsletter signup from Wade.Technology

Email: {request.email}
Signed up: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        """

        notification_html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #00D4FF 0%, #FF9500 100%); padding: 20px; border-radius: 5px 5px 0 0; }}
        .header h1 {{ color: white; margin: 0; font-size: 24px; }}
        .content {{ background: #f9f9f9; padding: 30px; border: 1px solid #ddd; border-radius: 0 0 5px 5px; }}
        .email-box {{ padding: 15px; background: white; border-left: 3px solid #00D4FF; font-size: 18px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📬 New Newsletter Signup</h1>
        </div>
        <div class="content">
            <p><strong>New subscriber:</strong></p>
            <div class="email-box">{request.email}</div>
            <p style="margin-top: 20px; color: #666; font-size: 14px;">
                Signed up: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            </p>
        </div>
    </div>
</body>
</html>
        """

        success = send_email(notification_subject, notification_text, notification_html)

        if success:
            return {
                "success": True,
                "message": "Successfully subscribed to newsletter"
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to process signup")

    except Exception as e:
        logger.error(f"❌ Error processing newsletter signup: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/visitor-log")
async def log_visitor(request: VisitorLogRequest):
    """
    Handle visitor log submission

    Stores casual visitor "hi" messages with optional interests
    """
    try:
        logger.info(f"👋 Visitor log from: {request.name or 'Anonymous'}")

        # Save to database
        db = SessionLocal()
        try:
            import json
            visitor = VisitorLog(
                name=request.name,
                location=request.location,
                interests=json.dumps(request.interests) if request.interests else None,
                message=request.message
            )
            db.add(visitor)
            db.commit()
            logger.info(f"✅ Saved visitor log to database (ID: {visitor.id})")
        except Exception as e:
            logger.error(f"❌ Database save error: {e}")
            db.rollback()
        finally:
            db.close()

        return {
            "success": True,
            "message": "Thanks for stopping by! 👋"
        }

    except Exception as e:
        logger.error(f"❌ Error processing visitor log: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/admin/contact-submissions")
async def get_contact_submissions(limit: int = 50, offset: int = 0):
    """Get recent contact form submissions"""
    try:
        db = SessionLocal()
        submissions = db.query(ContactSubmission).order_by(
            ContactSubmission.submitted_at.desc()
        ).offset(offset).limit(limit).all()

        return {
            "success": True,
            "count": len(submissions),
            "submissions": [
                {
                    "id": s.id,
                    "name": s.name,
                    "email": s.email,
                    "subject": s.subject,
                    "message": s.message,
                    "submitted_at": s.submitted_at.isoformat(),
                }
                for s in submissions
            ]
        }
    except Exception as e:
        logger.error(f"Error fetching submissions: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/admin/newsletter-subscribers")
async def get_newsletter_subscribers(active_only: bool = True, limit: int = 100, offset: int = 0):
    """Get newsletter subscribers"""
    try:
        db = SessionLocal()
        query = db.query(NewsletterSubscriber)

        if active_only:
            query = query.filter(NewsletterSubscriber.active == 1)

        subscribers = query.order_by(
            NewsletterSubscriber.subscribed_at.desc()
        ).offset(offset).limit(limit).all()

        return {
            "success": True,
            "count": len(subscribers),
            "subscribers": [
                {
                    "id": s.id,
                    "email": s.email,
                    "subscribed_at": s.subscribed_at.isoformat(),
                    "active": bool(s.active),
                }
                for s in subscribers
            ]
        }
    except Exception as e:
        logger.error(f"Error fetching subscribers: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@app.get("/api/admin/visitor-logs")
async def get_visitor_logs(limit: int = 100, offset: int = 0):
    """Get visitor logs"""
    try:
        db = SessionLocal()
        visitors = db.query(VisitorLog).order_by(
            VisitorLog.visited_at.desc()
        ).offset(offset).limit(limit).all()

        import json
        return {
            "success": True,
            "count": len(visitors),
            "visitors": [
                {
                    "id": v.id,
                    "name": v.name,
                    "location": v.location,
                    "interests": json.loads(v.interests) if v.interests else [],
                    "message": v.message,
                    "visited_at": v.visited_at.isoformat(),
                }
                for v in visitors
            ]
        }
    except Exception as e:
        logger.error(f"Error fetching visitor logs: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting Wade.Technology Contact API...")
    logger.info(f"Email Provider: SMTP (Migadu)")
    logger.info(f"SMTP Host: {SMTP_HOST}:{SMTP_PORT}")
    logger.info(f"SMTP Username: {SMTP_USERNAME}")
    logger.info(f"Sender Email: {SENDER_EMAIL}")
    logger.info(f"Recipient Email: {RECIPIENT_EMAIL}")
    logger.info(f"SMTP Configured: {smtp_configured}")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8003,
        log_level="info"
    )
