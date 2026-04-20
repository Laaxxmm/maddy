from datetime import datetime
from extensions import db


class Case(db.Model):
    __bind_key__ = "litigation"
    __tablename__ = "cases"

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    notice_id = db.Column(db.Integer, db.ForeignKey("notices.id"), nullable=False)
    assessment_year = db.Column(db.String(10), nullable=False)

    # AI analysis results (stored as JSON strings)
    legal_issues = db.Column(db.Text, nullable=True)           # JSON list of issue dicts
    demands = db.Column(db.Text, nullable=True)                # JSON list of {section, amount, description}
    action_items = db.Column(db.Text, nullable=True)           # JSON list
    doc_references = db.Column(db.Text, nullable=True)         # JSON list of documents to gather
    nature_of_proceedings = db.Column(db.Text, nullable=True)  # JSON dict {type, trigger, background, stage}

    # Q&A
    generated_questions = db.Column(db.Text, nullable=True)  # JSON list of question objects
    qa_answers = db.Column(db.Text, nullable=True)           # JSON dict {question_id: answer}
    facts_and_submissions = db.Column(db.Text, nullable=True)  # Free-form practitioner notes

    # Status
    status = db.Column(db.String(20), default="pending")
    # 'pending' -> 'analysed' -> 'in_qa' -> 'ready' -> 'generated'

    # Built Vidur AI prompts
    built_prompt_response = db.Column(db.Text, nullable=True)
    built_prompt_grounds = db.Column(db.Text, nullable=True)
    built_prompt_facts = db.Column(db.Text, nullable=True)
    built_prompt_detailed = db.Column(db.Text, nullable=True)

    # Generated document paths
    response_docx_path = db.Column(db.String(500), nullable=True)
    grounds_docx_path = db.Column(db.String(500), nullable=True)
    facts_docx_path = db.Column(db.String(500), nullable=True)
    detailed_docx_path = db.Column(db.String(500), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = db.relationship("litigation.models.client.Client", back_populates="cases")
    notice = db.relationship("litigation.models.notice.Notice", back_populates="case")
    references = db.relationship("litigation.models.case.CaseReference", back_populates="case", cascade="all, delete-orphan")
    additional_docs = db.relationship("litigation.models.case.CaseAdditionalDoc", back_populates="case", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Case {self.id} AY:{self.assessment_year} status:{self.status}>"


class CaseAdditionalDoc(db.Model):
    """Additional documents uploaded by the practitioner for a case."""
    __bind_key__ = "litigation"
    __tablename__ = "case_additional_docs"

    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("cases.id"), nullable=False)
    original_filename = db.Column(db.String(300), nullable=False)
    file_path = db.Column(db.String(500), nullable=True)
    extracted_text = db.Column(db.Text, nullable=True)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    case = db.relationship("litigation.models.case.Case", back_populates="additional_docs")

    def __repr__(self):
        return f"<CaseAdditionalDoc {self.original_filename}>"


class CaseReference(db.Model):
    __bind_key__ = "litigation"
    __tablename__ = "case_references"

    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("cases.id"), nullable=False)
    citation = db.Column(db.String(500), nullable=False)
    file_path = db.Column(db.String(500), nullable=True)
    file_name = db.Column(db.String(200), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    downloaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    case = db.relationship("litigation.models.case.Case", back_populates="references")

    def __repr__(self):
        return f"<CaseReference {self.citation}>"
