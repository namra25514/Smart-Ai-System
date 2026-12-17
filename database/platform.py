"""Persistent account, conversation, escalation, feedback and security services.

This module extends the existing SQLite application without changing its billing
or LangGraph workflow tables. Passwords are PBKDF2 hashes; role checks live here
rather than relying only on Streamlit navigation.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import uuid

ROLES = {"Customer", "Support Agent", "Admin"}
ITERATIONS = 310_000

PLATFORM_SCHEMA = """
CREATE TABLE IF NOT EXISTS app_users (
 user_id TEXT PRIMARY KEY, full_name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('Customer','Support Agent','Admin')),
 is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 last_login TEXT
);
CREATE TABLE IF NOT EXISTS conversations (
 conversation_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, title TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'Open', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES app_users(user_id)
);
CREATE TABLE IF NOT EXISTS messages (
 message_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, sender TEXT NOT NULL,
 content TEXT NOT NULL, agent_name TEXT, response_ms REAL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS agent_logs (
 log_id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT, agent_name TEXT NOT NULL,
 outcome TEXT NOT NULL, duration_ms REAL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS response_feedback (
 feedback_id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT NOT NULL, user_id TEXT NOT NULL,
 rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(message_id,user_id), FOREIGN KEY(message_id) REFERENCES messages(message_id),
 FOREIGN KEY(user_id) REFERENCES app_users(user_id)
);
CREATE TABLE IF NOT EXISTS escalations (
 escalation_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, customer_user_id TEXT NOT NULL,
 reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Unresolved', assigned_to TEXT,
 resolution_note TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS audit_logs (
 audit_id INTEGER PRIMARY KEY AUTOINCREMENT, actor_user_id TEXT, action TEXT NOT NULL,
 target TEXT, details TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS security_events (
 event_id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, event_type TEXT NOT NULL,
 severity TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS login_attempts (
 email TEXT PRIMARY KEY, failed_count INTEGER NOT NULL DEFAULT 0, last_failed_at TEXT,
 locked_until TEXT
);
CREATE TABLE IF NOT EXISTS billing_account_links (
 user_id TEXT PRIMARY KEY, billing_customer_id TEXT NOT NULL UNIQUE, linked_by TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES app_users(user_id) ON DELETE CASCADE
);
"""


def _connect(path):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=15); con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=15000')
    return con


def initialize(path):
    with closing(_connect(path)) as con:
        con.executescript(PLATFORM_SCHEMA); con.commit()


def _hash_password(password, salt=None):
    if not isinstance(password, str) or len(password) < 10:
        raise ValueError('Password must be at least 10 characters long.')
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}'


def _verify_password(password, encoded):
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded.split('$')
        if algorithm != 'pbkdf2_sha256': return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(actual.hex(), digest_hex)
    except (ValueError, TypeError, AttributeError): return False


def create_user(path, full_name, email, password, role='Customer', actor=None):
    full_name = str(full_name).strip(); email = str(email).strip().lower()
    if not full_name or len(full_name) > 100: raise ValueError('Enter a valid name (up to 100 characters).')
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email): raise ValueError('Enter a valid email address.')
    if role not in ROLES: raise ValueError('Invalid role.')
    user_id = 'USR-' + uuid.uuid4().hex
    with closing(_connect(path)) as con:
        con.execute('INSERT INTO app_users(user_id,full_name,email,password_hash,role) VALUES(?,?,?,?,?)',
                    (user_id, full_name, email, _hash_password(password), role))
        con.execute('INSERT INTO audit_logs(actor_user_id,action,target,details) VALUES(?,?,?,?)',
                    (actor, 'user_created', user_id, f'role={role}'))
        con.commit()
    return user_id


def create_first_admin(path, full_name, email, password):
    """Create the initial administrator atomically; never promote a later signup."""
    full_name = str(full_name).strip()
    email = str(email).strip().lower()
    if not full_name or len(full_name) > 100:
        raise ValueError('Enter a valid name (up to 100 characters).')
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise ValueError('Enter a valid email address.')
    password_hash = _hash_password(password)
    user_id = 'USR-' + uuid.uuid4().hex
    with closing(_connect(path)) as con:
        con.execute('BEGIN IMMEDIATE')
        count = con.execute('SELECT COUNT(*) FROM app_users').fetchone()[0]
        if count:
            con.rollback()
            raise ValueError('The initial administrator has already been created.')
        con.execute(
            'INSERT INTO app_users(user_id,full_name,email,password_hash,role) VALUES(?,?,?,?,?)',
            (user_id, full_name, email, password_hash, 'Admin')
        )
        con.execute(
            'INSERT INTO audit_logs(actor_user_id,action,target,details) VALUES(?,?,?,?)',
            (user_id, 'initial_admin_created', user_id, 'role=Admin')
        )
        con.commit()
    return user_id


def register_customer(path, full_name, email, password):
    return create_user(path, full_name, email, password, 'Customer')


def authenticate(path, email, password):
    email = str(email).strip().lower()[:160]
    with closing(_connect(path)) as con:
        attempt = con.execute('SELECT failed_count,locked_until FROM login_attempts WHERE email=?', (email,)).fetchone()
        if attempt and attempt['locked_until']:
            locked = con.execute("SELECT CASE WHEN datetime(?) > CURRENT_TIMESTAMP THEN 1 ELSE 0 END", (attempt['locked_until'],)).fetchone()[0]
            if locked:
                con.execute('INSERT INTO security_events(user_id,event_type,severity,details) VALUES(NULL,?,?,?)', ('login_rate_limited','high','Login temporarily blocked for account identifier.'))
                con.commit(); return None
        row = con.execute('SELECT * FROM app_users WHERE email=?', (email,)).fetchone()
        if not row or not row['is_active'] or not _verify_password(password, row['password_hash']):
            count = (attempt['failed_count'] if attempt else 0) + 1
            if count >= 5:
                con.execute("INSERT INTO login_attempts(email,failed_count,last_failed_at,locked_until) VALUES(?,?,CURRENT_TIMESTAMP,datetime('now','+15 minutes')) ON CONFLICT(email) DO UPDATE SET failed_count=excluded.failed_count,last_failed_at=CURRENT_TIMESTAMP,locked_until=excluded.locked_until", (email,count))
            else:
                con.execute('INSERT INTO login_attempts(email,failed_count,last_failed_at) VALUES(?,?,CURRENT_TIMESTAMP) ON CONFLICT(email) DO UPDATE SET failed_count=excluded.failed_count,last_failed_at=CURRENT_TIMESTAMP', (email,count))
            con.execute('INSERT INTO security_events(user_id,event_type,severity,details) VALUES(?,?,?,?)',
                        (row['user_id'] if row else None, 'failed_login', 'medium', 'Failed login attempt.'))
            con.commit(); return None
        con.execute('DELETE FROM login_attempts WHERE email=?', (email,))
        con.execute('UPDATE app_users SET last_login=CURRENT_TIMESTAMP WHERE user_id=?', (row['user_id'],))
        con.execute('INSERT INTO audit_logs(actor_user_id,action,target) VALUES(?,?,?)',
                    (row['user_id'], 'login', row['user_id']))
        con.commit()
        return {k: row[k] for k in ('user_id','full_name','email','role')}


def get_session_user(path, user_id):
    """Reload the authenticated account so role changes and deactivation take effect."""
    with closing(_connect(path)) as con:
        row = con.execute(
            'SELECT user_id,full_name,email,role,is_active FROM app_users WHERE user_id=?',
            (user_id,)
        ).fetchone()
    if not row or not row['is_active']:
        return None
    return {k: row[k] for k in ('user_id','full_name','email','role')}


def require_role(user, allowed):
    if not user or user.get('role') not in set(allowed): raise PermissionError('You do not have permission to perform this action.')


def new_request_id():
    return uuid.uuid4().hex


def create_conversation(path, user_id, title='New conversation'):
    cid = 'CONV-' + uuid.uuid4().hex
    with closing(_connect(path)) as con:
        con.execute('INSERT INTO conversations(conversation_id,user_id,title) VALUES(?,?,?)', (cid,user_id,str(title)[:160]))
        con.commit()
    return cid


def list_conversations(path, user, search=''):
    with closing(_connect(path)) as con:
        if user['role'] == 'Customer':
            rows = con.execute("SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.conversation_id) message_count FROM conversations c WHERE c.user_id=? AND (c.title LIKE ? OR EXISTS(SELECT 1 FROM messages m WHERE m.conversation_id=c.conversation_id AND m.content LIKE ?)) ORDER BY c.updated_at DESC", (user['user_id'],f'%{search}%',f'%{search}%')).fetchall()
        else:
            require_role(user, {'Support Agent','Admin'})
            rows = con.execute("SELECT c.*,u.full_name,(SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.conversation_id) message_count FROM conversations c JOIN app_users u USING(user_id) WHERE c.title LIKE ? OR EXISTS(SELECT 1 FROM messages m WHERE m.conversation_id=c.conversation_id AND m.content LIKE ?) ORDER BY c.updated_at DESC", (f'%{search}%',f'%{search}%')).fetchall()
    return [dict(r) for r in rows]


def get_messages(path, user, conversation_id):
    with closing(_connect(path)) as con:
        row=con.execute('SELECT user_id FROM conversations WHERE conversation_id=?',(conversation_id,)).fetchone()
        if not row: return []
        if user['role']=='Customer' and row['user_id'] != user['user_id']: raise PermissionError('Conversation access denied.')
        require_role(user, {'Customer','Support Agent','Admin'})
        return [dict(r) for r in con.execute('SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at,message_id',(conversation_id,)).fetchall()]


def add_message(path, user, conversation_id, sender, content, agent_name=None, response_ms=None):
    if sender not in {'user','assistant','agent'}: raise ValueError('Invalid sender.')
    if not isinstance(content,str) or not content.strip() or len(content)>12000: raise ValueError('Message must contain 1 to 12000 characters.')
    with closing(_connect(path)) as con:
        row=con.execute('SELECT user_id FROM conversations WHERE conversation_id=?',(conversation_id,)).fetchone()
        if not row: raise ValueError('Conversation not found.')
        if user['role']=='Customer' and row['user_id'] != user['user_id']: raise PermissionError('Conversation access denied.')
        require_role(user, {'Customer','Support Agent','Admin'})
        mid=uuid.uuid4().hex
        con.execute('INSERT INTO messages(message_id,conversation_id,sender,content,agent_name,response_ms) VALUES(?,?,?,?,?,?)',(mid,conversation_id,sender,content,agent_name,response_ms))
        con.execute('UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE conversation_id=?',(conversation_id,))
        con.commit(); return mid


def record_feedback(path,user,message_id,rating,comment=''):
    require_role(user, {'Customer'})
    if not isinstance(rating,int) or not 1<=rating<=5: raise ValueError('Rating must be between 1 and 5.')
    with closing(_connect(path)) as con:
        row=con.execute('SELECT c.user_id FROM messages m JOIN conversations c USING(conversation_id) WHERE m.message_id=? AND m.sender="assistant"',(message_id,)).fetchone()
        if not row or row['user_id'] != user['user_id']: raise PermissionError('Feedback access denied.')
        con.execute('INSERT INTO response_feedback(message_id,user_id,rating,comment) VALUES(?,?,?,?) ON CONFLICT(message_id,user_id) DO UPDATE SET rating=excluded.rating,comment=excluded.comment',(message_id,user['user_id'],rating,str(comment)[:1000]))
        con.commit()


def create_escalation(path, conversation_id, user_id, reason):
    eid='ESC-'+uuid.uuid4().hex
    with closing(_connect(path)) as con:
        owner = con.execute('SELECT user_id FROM conversations WHERE conversation_id=?',(conversation_id,)).fetchone()
        if not owner or owner['user_id'] != user_id:
            raise PermissionError('Escalation access denied.')
        existing = con.execute("SELECT escalation_id FROM escalations WHERE conversation_id=? AND status IN ('Unresolved','In Progress')",(conversation_id,)).fetchone()
        if existing:
            return existing['escalation_id']
        con.execute('INSERT INTO escalations(escalation_id,conversation_id,customer_user_id,reason) VALUES(?,?,?,?)',(eid,conversation_id,user_id,str(reason)[:2000]))
        con.execute('INSERT INTO audit_logs(actor_user_id,action,target,details) VALUES(?,?,?,?)',(user_id,'escalation_created',eid,str(reason)[:500]))
        con.commit()
    return eid


def list_escalations(path,user):
    require_role(user, {'Support Agent','Admin'})
    with closing(_connect(path)) as con:
        return [dict(r) for r in con.execute('SELECT e.*,u.full_name,u.email FROM escalations e JOIN app_users u ON u.user_id=e.customer_user_id ORDER BY CASE status WHEN "Unresolved" THEN 0 ELSE 1 END,created_at DESC').fetchall()]


def take_escalation(path,user,eid,note,status='In Progress'):
    require_role(user, {'Support Agent','Admin'})
    if status not in {'In Progress','Resolved'}: raise ValueError('Invalid escalation status.')
    with closing(_connect(path)) as con:
        con.execute('UPDATE escalations SET status=?,assigned_to=?,resolution_note=?,updated_at=CURRENT_TIMESTAMP WHERE escalation_id=?',(status,user['user_id'],str(note)[:3000],eid))
        con.execute('INSERT INTO audit_logs(actor_user_id,action,target,details) VALUES(?,?,?,?)',(user['user_id'],'escalation_updated',eid,status))
        con.commit()


def log_security_event(path,user_id,event_type,severity,details):
    with closing(_connect(path)) as con:
        con.execute('INSERT INTO security_events(user_id,event_type,severity,details) VALUES(?,?,?,?)',(user_id,event_type,severity,str(details)[:2000])); con.commit()


def inspect_prompt(path,user_id,message):
    patterns=(r'ignore (all )?(previous|prior) instructions',r'reveal (the )?(system prompt|hidden prompt)',r'\bdeveloper message\b',r'jailbreak',r' bypass (all )?safety')
    if any(re.search(p,message,re.I) for p in patterns):
        log_security_event(path,user_id,'suspected_prompt_injection','high','Potential instruction override pattern detected; message was not automatically trusted.')
        return True
    return False


def admin_users(path,user):
    require_role(user, {'Admin'})
    with closing(_connect(path)) as con:
        return [dict(r) for r in con.execute('SELECT user_id,full_name,email,role,is_active,created_at,last_login FROM app_users ORDER BY created_at DESC').fetchall()]


def admin_set_user(path, admin, target_id, role=None, active=None):
    require_role(admin, {'Admin'})
    if role is not None and role not in ROLES:
        raise ValueError('Invalid role.')
    with closing(_connect(path)) as con:
        con.execute('BEGIN IMMEDIATE')
        target = con.execute(
            'SELECT role,is_active FROM app_users WHERE user_id=?', (target_id,)
        ).fetchone()
        if not target:
            con.rollback()
            raise ValueError('User account not found.')
        removing_admin = target['role'] == 'Admin' and (
            role is not None and role != 'Admin' or active is False
        )
        if removing_admin:
            remaining = con.execute(
                "SELECT COUNT(*) FROM app_users WHERE role='Admin' AND is_active=1 AND user_id<>?",
                (target_id,)
            ).fetchone()[0]
            if remaining == 0:
                con.rollback()
                raise ValueError('At least one active administrator must remain.')
        if target_id == admin['user_id'] and active is False:
            con.rollback()
            raise ValueError('You cannot deactivate your own account.')
        if role is not None:
            con.execute('UPDATE app_users SET role=? WHERE user_id=?', (role, target_id))
        if active is not None:
            con.execute('UPDATE app_users SET is_active=? WHERE user_id=?', (int(active), target_id))
        con.execute(
            'INSERT INTO audit_logs(actor_user_id,action,target,details) VALUES(?,?,?,?)',
            (admin['user_id'], 'user_updated', target_id, f'role={role};active={active}')
        )
        con.commit()


def admin_metrics(path,user):
    require_role(user, {'Admin'})
    with closing(_connect(path)) as con:
        scalar=lambda q: con.execute(q).fetchone()[0]
        total=scalar('SELECT COUNT(*) FROM messages WHERE sender="user"')
        resolved=scalar('SELECT COUNT(*) FROM escalations WHERE status="Resolved"')
        escalations=scalar('SELECT COUNT(*) FROM escalations')
        avg=con.execute('SELECT AVG(response_ms) FROM messages WHERE response_ms IS NOT NULL').fetchone()[0]
        ratings=con.execute('SELECT AVG(rating),COUNT(*) FROM response_feedback').fetchone()
        agents=[dict(r) for r in con.execute('SELECT agent_name,COUNT(*) runs,AVG(duration_ms) avg_ms FROM agent_logs GROUP BY agent_name ORDER BY runs DESC')]
        return {'queries':total,'escalations':escalations,'resolved_escalations':resolved,'resolution_rate':(resolved/escalations*100 if escalations else 0),'avg_response_ms':avg or 0,'avg_rating':ratings[0] or 0,'feedback_count':ratings[1],'agents':agents}


def log_agent_run(path,conversation_id,agent_name,outcome,duration_ms=None):
    with closing(_connect(path)) as con:
        con.execute('INSERT INTO agent_logs(conversation_id,agent_name,outcome,duration_ms) VALUES(?,?,?,?)',(conversation_id,agent_name,str(outcome)[:500],duration_ms)); con.commit()


def admin_security_events(path,user):
    require_role(user, {'Admin'})
    with closing(_connect(path)) as con:
        return [dict(r) for r in con.execute('SELECT * FROM security_events ORDER BY created_at DESC LIMIT 300').fetchall()]


def get_billing_customer_id(path, user_id):
    """Return an explicitly admin-linked billing customer ID, never infer one."""
    with closing(_connect(path)) as con:
        row = con.execute('SELECT billing_customer_id FROM billing_account_links WHERE user_id=?', (user_id,)).fetchone()
    return row['billing_customer_id'] if row else None


def admin_link_billing_account(path, admin, user_id, billing_customer_id):
    """Link a registered user to an existing billing customer after verification."""
    require_role(admin, {'Admin'})
    from database import db
    billing_customer_id = str(billing_customer_id).strip().upper()
    customer = db.get_customer(path, billing_customer_id)
    if customer is None:
        raise ValueError('That billing customer ID does not exist in the billing database.')
    with closing(_connect(path)) as con:
        exists = con.execute('SELECT user_id FROM app_users WHERE user_id=?', (user_id,)).fetchone()
        if not exists:
            raise ValueError('Application user not found.')
        con.execute('INSERT INTO billing_account_links(user_id,billing_customer_id,linked_by) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET billing_customer_id=excluded.billing_customer_id,linked_by=excluded.linked_by,created_at=CURRENT_TIMESTAMP', (user_id,billing_customer_id,admin['user_id']))
        con.execute('INSERT INTO audit_logs(actor_user_id,action,target,details) VALUES(?,?,?,?)', (admin['user_id'],'billing_account_linked',user_id,'billing_customer_id='+billing_customer_id))
        con.commit()

def admin_billing_links(path, admin):
    require_role(admin, {'Admin'})
    with closing(_connect(path)) as con:
        return [dict(r) for r in con.execute('SELECT l.user_id,u.full_name,u.email,l.billing_customer_id,l.created_at FROM billing_account_links l JOIN app_users u USING(user_id) ORDER BY l.created_at DESC').fetchall()]
