import datetime
import json

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class TestResult(db.Model):
    __test__ = False  # not a pytest test class
    id = db.Column(db.Integer, primary_key=True)
    test_type = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.datetime.now)
    details = db.Column(db.Text, nullable=False)
    message = db.Column(db.Text, nullable=False)
    url = db.Column(db.String(2048), nullable=False)

    @classmethod
    def record(cls, test_type, url, report):
        """Store a test's report; the summary goes to `message`, the rest to `details`."""
        details = {k: v for k, v in report.items() if k != "summary_message"}
        row = cls(test_type=test_type, url=url, details=json.dumps(details),
                  message=report.get("summary_message", ""))
        db.session.add(row)
        return row
