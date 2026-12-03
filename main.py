from dotenv import load_dotenv
load_dotenv()
from auth_google import router as google_auth_router
from fastapi import FastAPI, HTTPException, File, UploadFile, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import delete  # <-- Added this for the delete endpoint
import io
import pypdf

import ai_service
import payment_service
import media_service
import file_service
import database
from database import SessionLocal

# 1. Create the app
app = FastAPI(title="Kingstool API")
app.include_router(google_auth_router, prefix="/auth/google", tags=["Google Auth"])
app.mount("/static", StaticFiles(directory="static"), name="static")

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- MODELS ---
class AuthRequest(BaseModel):
    username: str
    password: str

class PaymentRequest(BaseModel):
    username: str
    phone: str

class ChatRequest(BaseModel):
    username: str
    message: str

class MediaRequest(BaseModel):
    username: str
    prompt: str

class FileRequest(BaseModel):
    username: str
    prompt: str
    file_type: str

# --- ROUTES ---

@app.get("/")
def read_index():
    """Serve the frontend HTML page."""
    return FileResponse("static/index.html")

@app.post("/auth")
def auth(req: AuthRequest, db: Session = Depends(get_db)):
    """Login or register a user."""
    user = db.query(database.User).filter(database.User.username == req.username).first()
    if user:
        # Login
        if user.hashed_password != req.password:
            raise HTTPException(status_code=400, detail="Wrong password")
        return {"status": "login", "has_paid": user.has_paid}
    else:
        # Register
        new_user = database.User(username=req.username, hashed_password=req.password, has_paid=False)
        db.add(new_user)
        db.commit()
        return {"status": "registered", "has_paid": False}

@app.post("/pay")
def pay(req: PaymentRequest, db: Session = Depends(get_db)):
    """Initiate mobile money payment."""
    result = payment_service.initiate_payment(req.username, req.phone)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result.get("error", "Payment failed"))
    return result

@app.get("/payment-status/{reference_id}")
def payment_status(reference_id: str, db: Session = Depends(get_db)):
    """Poll this endpoint to check if payment is confirmed."""
    # The payment service handles the actual API check
    result = payment_service.verify_payment(reference_id)
    
    # We also update the database here as a fail-safe
    if result.get("status") == "paid":
        username = payment_service.pending_payments.get(reference_id)
        if username:
            user = db.query(database.User).filter(database.User.username == username).first()
            if user:
                user.has_paid = True
                db.commit()
                print(f"Database updated: {username} is now a paid user.")
                
    return result

@app.get("/history/{username}")
def get_history(username: str, db: Session = Depends(get_db)):
    """Get chat history for a user."""
    history = db.query(database.ChatHistory).filter(database.ChatHistory.username == username).all()
    return [{"role": h.role, "message": h.message} for h in history]

@app.post("/chat")
def chat(req: ChatRequest, db: Session = Depends(get_db)):
    """Only allow chat if the user is in DB and has paid."""
    user = db.query(database.User).filter(database.User.username == req.username).first()
    if not user or not user.has_paid:
        raise HTTPException(status_code=403, detail="Payment required")
    
    # Save User Message
    db.add(database.ChatHistory(username=req.username, role="user", message=req.message))
    db.commit()

    try:
        reply = ai_service.get_ai_response(req.username, req.message)
        
        # Save AI Reply
        db.add(database.ChatHistory(username=req.username, role="ai", message=reply))
        db.commit()
        
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-image")
def generate_image_endpoint(req: MediaRequest, db: Session = Depends(get_db)):
    user = db.query(database.User).filter(database.User.username == req.username).first()
    if not user or not user.has_paid:
        raise HTTPException(status_code=403, detail="Payment required")
    
    result = media_service.generate_image(req.prompt)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result.get("error", "Image generation failed"))
    return {"url": result["url"]}

@app.post("/generate-video")
def generate_video_endpoint(req: MediaRequest, db: Session = Depends(get_db)):
    user = db.query(database.User).filter(database.User.username == req.username).first()
    if not user or not user.has_paid:
        raise HTTPException(status_code=403, detail="Payment required")
    
    result = media_service.generate_video(req.prompt)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result.get("error", "Video generation failed"))
    return {"url": result["url"]}

@app.post("/generate-file")
def generate_file(req: FileRequest, db: Session = Depends(get_db)):
    user = db.query(database.User).filter(database.User.username == req.username).first()
    if not user or not user.has_paid:
        raise HTTPException(status_code=403, detail="Payment required")
    
    try:
        content = ai_service.generate_file_content(req.prompt, req.file_type)
        
        if req.file_type == "word":
            url = file_service.create_word(req.prompt, content)
        elif req.file_type == "excel":
            url = file_service.create_excel(req.prompt, content)
        elif req.file_type == "powerpoint":
            url = file_service.create_powerpoint(req.prompt, content)
        elif req.file_type == "pdf":
            url = file_service.create_pdf(req.prompt, content)
        else:
            raise HTTPException(status_code=400, detail="Invalid file type")
            
        return {"url": url, "message": f"Your {req.file_type} file is ready!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload-document")
async def upload_document(username: str, prompt: str, file: UploadFile = File(...), db: Session = Depends(get_db)):
    user = db.query(database.User).filter(database.User.username == username).first()
    if not user or not user.has_paid:
        raise HTTPException(status_code=403, detail="Payment required")
    
    try:
        content = await file.read()
        pdf_reader = pypdf.PdfReader(io.BytesIO(content))
        extracted_text = ""
        for page in pdf_reader.pages:
            extracted_text += page.extract_text() + "\n"
            
        if not extracted_text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from PDF.")

        reply = ai_service.analyze_document(username, extracted_text, prompt)
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File processing error: {str(e)}")

# --- MOVED THIS OUTSIDE THE FUNCTION ---
@app.delete("/clear-history/{username}")
def clear_history(username: str, db: Session = Depends(get_db)):
    """Delete all chat history for a user."""
    try:
        stmt = delete(database.ChatHistory).where(database.ChatHistory.username == username)
        db.execute(stmt)
        db.commit()
        return {"status": "success", "message": "History cleared"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))