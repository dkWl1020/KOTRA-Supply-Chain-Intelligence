"""Explicit, audited alias review for the isolated candidate catalog.

No automatic cross-language merges and no writes to the production database.
"""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ingest.curate import ALLOWED, _create, normalized_name


def _schema(db):
    _create(db)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS alias_review_log (
        review_id INTEGER PRIMARY KEY,
        entity_type TEXT NOT NULL,
        candidate_id INTEGER NOT NULL REFERENCES candidate_entities(candidate_id),
        alias TEXT NOT NULL,
        normalized_alias TEXT NOT NULL,
        decision TEXT NOT NULL CHECK(decision IN ('approve','reject')),
        reviewer TEXT NOT NULL,
        reason TEXT NOT NULL,
        evidence_ref TEXT NOT NULL,
        reviewed_at TEXT NOT NULL
    );
    """)


def review_alias(*, root, entity_type, candidate_id, alias, decision, reviewer, reason, evidence_ref):
    """Review a proposed alias; only explicit approval adds a mapping.

    Existing mappings cannot be reassigned. A rejection records the decision only.
    """
    if entity_type not in ALLOWED or decision not in {'approve', 'reject'}:
        raise ValueError('Invalid entity type or decision')
    if isinstance(candidate_id, bool) or not isinstance(candidate_id, int) or candidate_id < 1:
        raise ValueError('Invalid candidate ID')
    if not all(isinstance(v, str) and v.strip() for v in (reviewer, reason, evidence_ref)):
        raise ValueError('Reviewer, reason, and evidence reference are required')
    key = normalized_name(alias)
    path = Path(root).resolve() / 'runtime' / 'candidates.sqlite'
    if not path.is_file():
        raise FileNotFoundError('Candidate database missing; promote a batch first')
    with closing(sqlite3.connect(path, timeout=30)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        _schema(db)
        with db:
            target = db.execute('SELECT entity_type FROM candidate_entities WHERE candidate_id=?', (candidate_id,)).fetchone()
            if target is None or target[0] != entity_type:
                raise ValueError('Candidate not found for entity type')
            mapped = db.execute('SELECT candidate_id FROM candidate_aliases WHERE entity_type=? AND normalized_alias=?', (entity_type, key)).fetchone()
            if decision == 'approve' and mapped is not None and mapped[0] != candidate_id:
                raise ValueError('Alias already assigned to another candidate; manual reconciliation required')
            now = datetime.now(timezone.utc).isoformat()
            db.execute('INSERT INTO alias_review_log(entity_type,candidate_id,alias,normalized_alias,decision,reviewer,reason,evidence_ref,reviewed_at) VALUES (?,?,?,?,?,?,?,?,?)',
                       (entity_type, candidate_id, alias, key, decision, reviewer.strip(), reason.strip(), evidence_ref.strip(), now))
            if decision == 'approve' and mapped is None:
                db.execute('INSERT INTO candidate_aliases(entity_type,normalized_alias,candidate_id,original_alias) VALUES (?,?,?,?)',
                           (entity_type, key, candidate_id, alias))
            return {'decision': decision, 'candidate_id': candidate_id, 'alias': alias, 'mapped': decision == 'approve'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--entity-type', required=True, choices=sorted(ALLOWED))
    parser.add_argument('--candidate-id', type=int, required=True)
    parser.add_argument('--alias', required=True)
    parser.add_argument('--decision', choices=['approve', 'reject'], required=True)
    parser.add_argument('--reviewer', required=True)
    parser.add_argument('--reason', required=True)
    parser.add_argument('--evidence-ref', required=True)
    args = parser.parse_args()
    print(json.dumps(review_alias(**vars(args)), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
