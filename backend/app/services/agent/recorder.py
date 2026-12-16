"""WP-02 — RunRecorder: ghi run_events theo seq (replay/dev endpoint).

Mỗi lượt chat 1 recorder (run_id chung với usage_logs/tool_audit từ WP-01).
Commit mỗi event — sống sót cả khi lượt chat chết giữa chừng.
"""
from sqlalchemy.orm import Session

from app.models.run_record import RunEvent


class RunRecorder:
    def __init__(self, db: Session, run_id: str):
        self._db = db
        self._run_id = run_id
        self._seq = 0

    @property
    def run_id(self) -> str:
        return self._run_id

    def record(self, kind: str, payload: dict | None = None) -> None:
        self._seq += 1
        self._db.add(RunEvent(
            run_id=self._run_id,
            seq=self._seq,
            kind=kind,
            payload=payload,
        ))
        self._db.commit()
