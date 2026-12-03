import os
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
import smtplib
from email.message import EmailMessage
from database import SessionLocal, User

router = APIRouter()

# Setup OAuth
oauth = OAuth()
oauth.register(
    name='google',
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

def send_confirmation_email(to_email: str):
    """Sends a welcome email after successful login"""
    smtp_user = os.getenv("GMAIL_ADDRESS")
    smtp_password = os.getenv("GMAIL_APP_PASSWORD")
    
    # If you haven't set up Gmail, it will just print to console instead of crashing
    if not smtp_user or not smtp_password:
        print(f"[EMAIL SIMULATION] Welcome {to_email}! You have logged into Kingstool.")
        return

    msg = EmailMessage()
    msg["Subject"] = "Welcome to Kingstool AI!"
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg.set_content(f"Hello!\n\nYou have successfully logged into Kingstool using your Google account ({to_email}).\n\nEnjoy!")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        print(f"Confirmation email sent to {to_email}")
    except Exception as e:
        print(f"Failed to send email: {e}")

@router.get("/login")
async def login(request: Request):
    # The URL Google will redirect back to
    redirect_uri = request.url_for('auth_google_callback')
    return await oauth.google.authorize_redirect(request, redirect_uri)

@router.get("/callback")
async def auth_google_callback(request: Request):
    try:
        # Get the token from Google
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get('userinfo')
        
        if not user_info:
            return RedirectResponse(url="/?error=Google+Auth+Failed")
            
        email = user_info.get("email")
        
        # --- DATABASE LOGIC ---
        db = SessionLocal()
        user = db.query(User).filter(User.username == email).first()
        
        if not user:
            # Register them automatically if they don't exist
            new_user = User(username=email, hashed_password="google_oauth_no_password", has_paid=False)
            db.add(new_user)
            db.commit()
            print(f"New user registered via Google: {email}")
        else:
            print(f"Existing user logged in via Google: {email}")
            
        db.close()
        
        # Send the email
        send_confirmation_email(email)
        
        # Redirect them back to the frontend with a success parameter
        return RedirectResponse(url=f"/?login_success={email}")
        
    except Exception as e:
        print(f"OAuth Error: {e}")
        return RedirectResponse(url="/?error=Auth+Failed")