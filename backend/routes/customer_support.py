from uuid import uuid4
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import SessionLocal
from backend.models import Customer, SupportTicket
from backend.services.auth_dependencies import require_customer


router = APIRouter(prefix="/customer/support", tags=["Customer Support"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class TicketRequest(BaseModel):
    subject: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    priority: Literal["low", "normal", "high"] = "normal"


def serialize_ticket(ticket):
    return {
        "id": str(ticket.id),
        "ticket_number": ticket.ticket_number,
        "subject": ticket.subject,
        "description": ticket.description,
        "status": ticket.status,
        "priority": ticket.priority,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
    }


@router.get("/tickets")
def list_my_tickets(
    current_user=Depends(require_customer),
    db: Session = Depends(get_db),
):
    customer = db.query(Customer).filter(Customer.user_id == current_user["id"]).first()
    if not customer:
        return {"tickets": []}
    tickets = (db.query(SupportTicket)
               .filter(SupportTicket.customer_id == customer.id)
               .order_by(SupportTicket.created_at.desc()).all())
    return {"tickets": [serialize_ticket(ticket) for ticket in tickets]}


@router.post("/tickets", status_code=201)
def create_ticket(
    payload: TicketRequest,
    current_user=Depends(require_customer),
    db: Session = Depends(get_db),
):
    customer = db.query(Customer).filter(Customer.user_id == current_user["id"]).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer profile not found")
    ticket = SupportTicket(
        ticket_number=f"NX-{uuid4().hex[:8].upper()}",
        customer_id=customer.id,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        priority=payload.priority,
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return serialize_ticket(ticket)
