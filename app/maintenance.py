"""Remove expired sign-in records only. Run: python -m app.maintenance"""
import time

from app import main as m


def purge_expired(db, now=None):
    now = int(now or time.time())
    old = now - 30 * 86400
    db.query(m.RefreshToken).filter(m.RefreshToken.expires_at < now).delete(synchronize_session=False)
    db.query(m.RefreshSession).filter(~m.RefreshSession.token_hash.in_(db.query(m.RefreshToken.token_hash))
                                      ).delete(synchronize_session=False)
    db.query(m.LoginSession).filter(m.LoginSession.last_used < old).delete(synchronize_session=False)
    db.query(m.LoginThrottle).filter(m.LoginThrottle.updated_at < now - m.LOCK_SECONDS
                                     ).delete(synchronize_session=False)
    db.commit()


if __name__ == "__main__":
    with m.SessionLocal() as session:
        purge_expired(session)
    print("Expired sign-in records removed")
