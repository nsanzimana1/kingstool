import os
from lmbtech import LMBTechClient, generate_reference_id
from database import SessionLocal, User

SIMULATE_PAYMENTS = os.getenv("SIMULATE_PAYMENTS", "true").lower() == "true"

if not SIMULATE_PAYMENTS:
    client = LMBTechClient(
        app_key=os.getenv("LMBTECH_APP_KEY"),
        secret_key=os.getenv("LMBTECH_SECRET_KEY")
    )

pending_payments = {}  # reference_id -> username

def initiate_payment(username: str, phone: str, amount_rwf: int = 500):
    """Initiate a mobile money charge."""
    ref = generate_reference_id("KING")
    pending_payments[ref] = username

    if SIMULATE_PAYMENTS:
        print(f"\n[SIMULATION] USSD prompt would be sent to {phone} for {amount_rwf} RWF.")
        print(f"[SIMULATION] Use Reference ID: {ref} to verify payment.\n")
        return {"success": True, "reference_id": ref, "message": "Simulated USSD prompt sent."}

    result = client.momo.collect_verified(
        phone=phone,
        amount=amount_rwf,
        reference_id=ref,
        email="user@kingstool.rw",
        name="Kingstool User",
        callback_url="https://kingstool.rw/callback",
        service_paid="Kingstool AI Credits"
    )

    if result.success:
        return {"success": True, "reference_id": ref, "message": "USSD prompt sent."}
    else:
        return {"success": False, "error": result.error_message}

def verify_payment(reference_id: str) -> dict:
    """Check if a payment has been confirmed and update DB."""
    if reference_id not in pending_payments:
        return {"status": "error", "message": "Invalid reference ID"}

    username = pending_payments[reference_id]
    is_paid = False

    if SIMULATE_PAYMENTS:
        is_paid = True
    else:
        status = client.momo.status(reference_id)
        if status.is_paid:
            is_paid = True
        elif status.is_failed:
            return {"status": "failed", "message": "Payment failed or cancelled."}
        else:
            return {"status": "pending", "message": "Waiting for confirmation..."}

    # If paid, update the database instantly
    if is_paid:
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.username == username).first()
            if user:
                user.has_paid = True
                db.commit()
            pending_payments.pop(reference_id, None) # Clean up
        finally:
            db.close()
        return {"status": "paid", "message": "Payment confirmed. You can chat now!"}