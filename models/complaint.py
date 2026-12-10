"""Category, Complaint, and StatusHistory SQLAlchemy models."""

import uuid
from datetime import datetime, timezone
from database import db

VALID_STATUSES = ("Pending", "In Progress", "Resolved", "Rejected")
VALID_PRIORITIES = ("High", "Medium", "Low")


def utc_now():
    """Return current naive UTC datetime compatible with MySQL DATETIME."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def generate_complaint_code() -> str:
    """Generate a unique human-readable complaint identifier."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    token = uuid.uuid4().hex[:6].upper()
    return f"CMP-{stamp}-{token}"


class Category(db.Model):
    """Problem category lookup table."""

    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    category_name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)

    complaints = db.relationship("Complaint", back_populates="category", lazy="dynamic")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category_name": self.category_name,
            "description": self.description,
        }

    def __repr__(self) -> str:
        return f"<Category {self.id} {self.category_name}>"


class Complaint(db.Model):
    """Community problem report submitted by a user."""

    __tablename__ = "complaints"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('Pending', 'In Progress', 'Resolved', 'Rejected')",
            name="ck_complaints_status",
        ),
        db.CheckConstraint(
            "predicted_priority IN ('High', 'Medium', 'Low')",
            name="ck_complaints_predicted_priority",
        ),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    complaint_id = db.Column(db.String(32), unique=True, nullable=False, index=True, default=generate_complaint_code)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    image_filename = db.Column(db.String(255), nullable=True)
    location = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    incident_datetime = db.Column(db.DateTime, nullable=True)
    predicted_category = db.Column(db.String(100), nullable=True)
    predicted_priority = db.Column(db.String(20), nullable=False, default="Medium")
    assigned_priority = db.Column(db.String(20), nullable=True)
    status = db.Column(db.String(30), nullable=False, default="Pending", index=True)
    admin_remarks = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utc_now, onupdate=utc_now)

    user = db.relationship("User", back_populates="complaints")
    category = db.relationship("Category", back_populates="complaints")
    status_history = db.relationship(
        "StatusHistory",
        back_populates="complaint",
        cascade="all, delete-orphan",
        order_by="StatusHistory.changed_at.asc()",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="complaint",
        cascade="all, delete-orphan",
    )

    @property
    def effective_priority(self) -> str:
        """Return admin-assigned priority if present, otherwise AI-predicted priority."""
        return self.assigned_priority or self.predicted_priority

    def to_dict(self, include_user: bool = False) -> dict:
        """Serialize complaint record for API responses."""
        data = {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "user_id": self.user_id,
            "category_id": self.category_id,
            "category_name": self.category.category_name if self.category else None,
            "title": self.title,
            "description": self.description,
            "image_filename": self.image_filename,
            "location": self.location,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "incident_datetime": self.incident_datetime.isoformat() if self.incident_datetime else None,
            "predicted_category": self.predicted_category,
            "predicted_priority": self.predicted_priority,
            "assigned_priority": self.assigned_priority,
            "effective_priority": self.effective_priority,
            "status": self.status,
            "admin_remarks": self.admin_remarks,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_user and self.user:
            data["user"] = self.user.to_dict()
        return data

    def __repr__(self) -> str:
        return f"<Complaint {self.complaint_id} status={self.status}>"


class StatusHistory(db.Model):
    """Audit log of every status transition on a complaint."""

    __tablename__ = "status_history"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    complaint_id = db.Column(
        db.Integer,
        db.ForeignKey("complaints.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status = db.Column(db.String(30), nullable=True)
    new_status = db.Column(db.String(30), nullable=False)
    admin_remarks = db.Column(db.Text, nullable=True)
    changed_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    complaint = db.relationship("Complaint", back_populates="status_history")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "complaint_id": self.complaint_id,
            "previous_status": self.previous_status,
            "new_status": self.new_status,
            "admin_remarks": self.admin_remarks,
            "changed_at": self.changed_at.isoformat() if self.changed_at else None,
        }

    def __repr__(self) -> str:
        return f"<StatusHistory complaint={self.complaint_id} {self.previous_status}->{self.new_status}>"

