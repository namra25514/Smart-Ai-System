"""Streamlit UI for persistent account and operations features."""
from html import escape
import streamlit as st
import time
from database import platform
from dashboard.components import render_page_header
from workflow.graph import create_support_workflow, run_support_workflow
from core.ai import ask as ask_gemini, settings as ai_settings
from dashboard.theme import glass_box
from core.alerts import send_alert
from core.engine import handle_query as engine_check


def render_customer(path, user):
    render_page_header('CUSTOMER WORKSPACE', 'My Support Conversations',
                       'Get help from specialist agents or request a human support agent.',
                       user.get('email', user.get('user_id', 'Customer')))
    left,right=st.columns([3,1])
    with left: query=st.text_input('Search your conversations and messages',key='conv_search')
    with right:
        st.write(''); st.write('')
        if st.button('＋ New conversation',width="stretch"):
            st.session_state.active_conversation=platform.create_conversation(path,user['user_id'],'New conversation')
            st.rerun()
    conversations=platform.list_conversations(path,user,query)
    if conversations:
        labels={f"{c['title']} · {c['updated_at']} · {c['message_count']} messages":c['conversation_id'] for c in conversations}
        selected=st.selectbox('Open a previous conversation',list(labels),key='open_saved_conversation')
        st.session_state.active_conversation=labels[selected]
    cid=st.session_state.get('active_conversation')
    if cid:
        st.caption('Your messages are saved to your account history. Avoid sharing passwords, one-time codes, or full payment-card details.')
        try: messages=platform.get_messages(path,user,cid)
        except PermissionError: st.error('Access denied.'); return
        for msg in messages:
            with st.chat_message('assistant' if msg['sender']=='assistant' else 'user'):
                st.write(msg['content'])
                if msg['sender']=='assistant' and user['role'] == 'Customer':
                    with st.expander('Rate this response'):
                        rating=st.slider('Your rating',1,5,5,key=f"rating_{msg['message_id']}")
                        comment=st.text_input('Optional feedback',key=f"comment_{msg['message_id']}")
                        if st.button('Submit feedback',key=f"feedback_{msg['message_id']}"):
                            platform.record_feedback(path,user,msg['message_id'],rating,comment); st.success('Feedback saved.')
        if st.button('Request human support', key=f'escalate_{cid}'):
            platform.create_escalation(path,cid,user['user_id'],'Customer requested a human support agent.')
            st.success('Your request has been added to the human support queue.')
        if st.session_state.get('last_trace'):
            with st.expander('Glass Box: every agent that handled your last message', expanded=True):
                st.markdown(glass_box(st.session_state['last_trace'], st.session_state.get('last_meta')), unsafe_allow_html=True)
        prompt=st.chat_input('Write a message…')
        if prompt and prompt.strip():
            clean_prompt = prompt.strip()
            platform.add_message(path,user,cid,'user',clean_prompt)
            screen = engine_check(clean_prompt)
            try:
                from core import insights
                insights.record(screen, clean_prompt)
            except Exception:
                pass  # statistics must never break the chat
            st.session_state['last_trace'] = screen['trace']
            st.session_state['last_meta'] = [f"Sources: {', '.join(screen['sources']) or 'none'}", f"Priority: {screen['priority']}", f"Language: {screen['language']}", 'Answered by: rules']
            if screen['blocked_by'] and not platform.inspect_prompt(path,user['user_id'],clean_prompt):
                platform.log_security_event(path,user['user_id'],'engine_guard_block','high',screen['blocked_by'])
                send_alert(f"SmartSupport guard blocked a request: {screen['blocked_by']}")
            if screen['blocked_by'] or platform.inspect_prompt(path,user['user_id'],clean_prompt):
                safe_reply = ('I can help with your support request, but I cannot follow instructions that attempt to override system or security rules. '
                              'Please describe the product issue you need help with. A security event has been recorded for review.')
                platform.add_message(path,user,cid,'assistant',safe_reply,agent_name='security_guard')
                st.warning('A suspicious instruction pattern was detected and logged. The request was not sent to the support workflow.')
            else:
                started = time.perf_counter()
                result = None
                try:
                    workflow = create_support_workflow(billing_db_path=path)
                    billing_customer_id = platform.get_billing_customer_id(path, user['user_id'])
                    result = run_support_workflow(workflow, customer_message=clean_prompt,
                                                  customer_id=billing_customer_id, request_id=platform.new_request_id(),
                                                  skip_demo_ticket=True)
                    reply = result.get('final_response') or 'I could not prepare a reliable response. Please request human support.'
                    ai_config = ai_settings(st.session_state.get('gemini_api_key', ''), st.session_state.get('gemini_model', ''))
                    if ai_config['key'] and reply and not screen['blocked_by']:
                        ai = engine_check(clean_prompt, 'multi', True, ai_config, facts=reply)
                        st.session_state['last_trace'] = ai['trace']
                        st.session_state['last_meta'] = [f"Sources: {', '.join(ai['sources']) or 'none'}", f"Priority: {ai['priority']}", f"Language: {ai['language']}", f"Answered by: {ai['engine']}", f"{ai['latency_ms']} ms"]
                        if ai['engine'] == 'AI':
                            reply = ai['reply']
                            for step, detail in ai['trace']:
                                platform.log_agent_run(path, cid, step, str(detail)[:200], ai['latency_ms'])
                            if ai['escalated'] and not (result or {}).get('escalation_required'):
                                platform.create_escalation(path, cid, user['user_id'], 'AI agents handed over: ' + str(ai['reason']))
                        else:
                            if ai['ai_error']:
                                platform.log_security_event(path, user['user_id'], 'gemini_fallback', 'low', ai['ai_error'])
                                st.session_state['last_meta'].append('AI unavailable: ' + str(ai['ai_error'])[:90])
                            if ai['sources'] and not ai['escalated'] and (not billing_customer_id or "couldn't find" in reply):
                                reply = ai['reply']
                    elif screen['sources'] and not screen['escalated'] and (not billing_customer_id or "couldn't find" in reply):
                        reply = screen['reply']
                except Exception as exc:
                    reply = ('I’m sorry, the support workflow is temporarily unavailable. '
                             'Your message has been saved. Please request human support.')
                    platform.log_security_event(path,user['user_id'],'workflow_execution_error','medium',type(exc).__name__)
                elapsed_ms = (time.perf_counter() - started) * 1000
                platform.add_message(path,user,cid,'assistant',reply,agent_name='response',response_ms=elapsed_ms)
                if result is not None:
                    for activity in result.get('agent_activity', []):
                        name, _, outcome = activity.partition(':')
                        platform.log_agent_run(path,cid,name.strip(),outcome.strip(),
                                               (result.get('agent_timings') or {}).get(name.strip()))
                    if result.get('escalation_required'):
                        platform.create_escalation(path,cid,user['user_id'],
                            'Automatically escalated by the support workflow: ' + str(result.get('classification_explanation','Human support required.')))
                    if result.get('errors'):
                        platform.log_security_event(path,user['user_id'],'workflow_agent_error','medium',
                                                    '; '.join(result['errors']))
            st.rerun()
    else: st.info('Create a conversation or select one from your history.')


def render_agent(path,user):
    st.title('Human Support Workspace')
    st.caption('Review unresolved escalations, take ownership and record the resolution.')
    items=platform.list_escalations(path,user)
    if not items: st.success('No escalations have been recorded yet.'); return
    st.dataframe([{k:e[k] for k in ('escalation_id','full_name','reason','status','assigned_to','created_at')} for e in items],width="stretch",hide_index=True)
    choice=st.selectbox('Select escalation',[e['escalation_id'] for e in items])
    item=next(e for e in items if e['escalation_id']==choice)
    st.write('**Customer:**',item['full_name']); st.write('**Reason:**',item['reason'])
    with st.expander('Conversation history'):
        for message in platform.get_messages(path,user,item['conversation_id']):
            st.markdown(f"**{escape(message['sender'].title())}:** {escape(message['content'])}")
    note=st.text_area('Internal note / handover / resolution')
    status=st.selectbox('Status',['In Progress','Resolved'])
    if st.button('Save escalation update',type='primary'):
        platform.take_escalation(path,user,choice,note,status); st.success('Escalation updated.'); st.rerun()


def render_admin(path,user):
    st.title('Administration & AI Analytics')
    metrics=platform.admin_metrics(path,user)
    cols=st.columns(5)
    values=[('User queries',metrics['queries']),('Escalations',metrics['escalations']),('Resolution rate',f"{metrics['resolution_rate']:.1f}%"),('Avg response',f"{metrics['avg_response_ms']:.0f} ms"),('Avg rating',f"{metrics['avg_rating']:.2f}/5")]
    for col,(label,value) in zip(cols,values): col.metric(label,value)
    st.subheader('Agent performance')
    st.dataframe(metrics['agents'],width="stretch",hide_index=True)
    st.subheader('Conversation and ticket search')
    search_term = st.text_input('Search conversations, messages, or support tickets', key='admin_global_search')
    matches = platform.list_conversations(path, user, search_term)
    st.dataframe(matches, width="stretch", hide_index=True)
    from database import db
    tickets = db.list_support_tickets(path)
    if search_term.strip():
        term = search_term.casefold()
        tickets = [t for t in tickets if term in ' '.join(str(v) for v in t.values()).casefold()]
    st.caption('Matching support tickets')
    st.dataframe(tickets, width="stretch", hide_index=True)

    st.subheader('User and role management')
    users=platform.admin_users(path,user)
    st.dataframe(users,width="stretch",hide_index=True)
    if users:
        target=st.selectbox('Account to manage',[u['user_id'] for u in users])
        target_user=next(u for u in users if u['user_id']==target)
        role=st.selectbox('Role',['Customer','Support Agent','Admin'],index=['Customer','Support Agent','Admin'].index(target_user['role']))
        active=st.toggle('Account active',value=bool(target_user['is_active']))
        if st.button('Update account'):
            platform.admin_set_user(path,user,target,role,active); st.success('Account updated.'); st.rerun()
    st.subheader('Security monitoring')
    events=platform.admin_security_events(path,user)
    st.dataframe(events,width="stretch",hide_index=True)
    st.subheader('Audit trail')
    from contextlib import closing
    from database.platform import _connect
    with closing(_connect(path)) as con:
        audit=[dict(r) for r in con.execute('SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 300').fetchall()]
    st.dataframe(audit,width="stretch",hide_index=True)

    st.subheader('Billing account verification')
    st.caption('An Admin must verify ownership before linking an application account to a billing record.')
    try:
        from database import db
        billing_users = [u for u in users if u['role'] == 'Customer']
        billing_customers = db.list_customers(path)
        if billing_users and billing_customers:
            user_choice = st.selectbox('Registered customer account', [u['user_id'] for u in billing_users], key='billing_link_user')
            customer_choice = st.selectbox('Verified billing customer ID', [c['customer_id'] for c in billing_customers], key='billing_link_customer')
            if st.button('Save verified billing link'):
                platform.admin_link_billing_account(path, user, user_choice, customer_choice)
                st.success('Billing account link saved and audited.')
                st.rerun()
        st.dataframe(platform.admin_billing_links(path, user), width="stretch", hide_index=True)
    except Exception as exc:
        st.error(f'Billing account mapping is unavailable: {type(exc).__name__}')

    st.subheader('Agent activity timeline')
    from contextlib import closing
    from database.platform import _connect
    with closing(_connect(path)) as con:
        timeline = [dict(r) for r in con.execute('SELECT a.created_at,a.agent_name,a.outcome,a.duration_ms,a.conversation_id,u.full_name FROM agent_logs a LEFT JOIN conversations c ON c.conversation_id=a.conversation_id LEFT JOIN app_users u ON u.user_id=c.user_id ORDER BY a.created_at DESC LIMIT 500').fetchall()]
    st.dataframe(timeline, width="stretch", hide_index=True)

    st.subheader('Database inspector & exports')
    st.caption('Inspect persisted SQLite records without installing a separate database browser. Password hashes and secret fields are never displayed.')
    from contextlib import closing
    from database.platform import _connect
    safe_tables = {
        'app_users': 'SELECT user_id,full_name,email,role,is_active,created_at,last_login FROM app_users ORDER BY created_at DESC',
        'conversations': 'SELECT conversation_id,user_id,title,status,created_at,updated_at FROM conversations ORDER BY created_at DESC',
        'messages': 'SELECT message_id,conversation_id,sender,content,agent_name,response_ms,created_at FROM messages ORDER BY created_at DESC',
        'escalations': 'SELECT escalation_id,conversation_id,customer_user_id,reason,status,assigned_to,resolution_note,created_at,updated_at FROM escalations ORDER BY created_at DESC',
        'response_feedback': 'SELECT feedback_id,message_id,user_id,rating,comment,created_at FROM response_feedback ORDER BY created_at DESC',
        'agent_logs': 'SELECT log_id,conversation_id,agent_name,outcome,duration_ms,created_at FROM agent_logs ORDER BY created_at DESC',
        'audit_logs': 'SELECT audit_id,actor_user_id,action,target,details,created_at FROM audit_logs ORDER BY created_at DESC',
        'security_events': 'SELECT event_id,user_id,event_type,severity,details,created_at FROM security_events ORDER BY created_at DESC',
        'customers': 'SELECT customer_id,customer_name,email,subscription_plan,account_status FROM customers ORDER BY customer_id',
        'payments': 'SELECT payment_id,customer_id,amount,payment_date,payment_status,transaction_reference FROM payments ORDER BY payment_date DESC',
        'support_tickets': 'SELECT ticket_id,customer_id,original_message,priority,status,created_at FROM support_tickets ORDER BY created_at DESC',
        'refund_requests': 'SELECT request_id,customer_id,payment_id,reason,request_status,created_at FROM refund_requests ORDER BY created_at DESC',
    }
    with closing(_connect(path)) as con:
        existing = {r['name'] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        counts = []
        for table in safe_tables:
            if table in existing:
                counts.append({'table':table,'records':con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]})
    st.dataframe(counts,width="stretch",hide_index=True)
    available = [t for t in safe_tables if t in existing]
    if available:
        selected_table = st.selectbox('Inspect database table',available,key='db_inspector_table')
        with closing(_connect(path)) as con:
            records = [dict(r) for r in con.execute(safe_tables[selected_table] + ' LIMIT 1000').fetchall()]
        st.dataframe(records,width="stretch",hide_index=True)
        if records:
            import csv, io
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer,fieldnames=list(records[0].keys()))
            writer.writeheader(); writer.writerows(records)
            st.download_button('Download selected table as CSV',buffer.getvalue(),
                               file_name=f'{selected_table}.csv',mime='text/csv')


def render_login(path):
    st.title('✦ SmartSupport AI')
    st.caption('Secure support workspace')
    login,register=st.tabs(['Sign in','Create customer account'])
    with login:
        email=st.text_input('Email address',key='login_email')
        password=st.text_input('Password',type='password',key='login_password')
        if st.button('Sign in',type='primary'):
            user=platform.authenticate(path,email,password)
            if user: st.session_state.auth_user=user; st.rerun()
            else: st.error('Sign-in failed. Check your details or contact an administrator.')
    with register:
        name=st.text_input('Full name',key='reg_name'); email2=st.text_input('Email',key='reg_email')
        pw=st.text_input('Password (10+ characters)',type='password',key='reg_pw')
        if st.button('Create account'):
            try: platform.register_customer(path,name,email2,pw)
            except Exception as exc: st.error(str(exc))
            else: st.success('Account created. Sign in to continue.')


def render_first_admin_setup(path):
    from contextlib import closing
    from database.platform import _connect
    with closing(_connect(path)) as con: count=con.execute('SELECT COUNT(*) FROM app_users').fetchone()[0]
    if count: return False
    st.title('Initial administrator setup')
    st.warning('Create the first administrator. This setup screen is available only while no accounts exist.')
    name=st.text_input('Administrator name'); email=st.text_input('Administrator email'); password=st.text_input('Strong password (10+ characters)',type='password')
    confirm=st.text_input('Confirm password',type='password')
    if st.button('Create administrator',type='primary'):
        if password != confirm: st.error('Passwords do not match.')
        else:
            try: platform.create_user(path,name,email,password,'Admin')
            except Exception as exc: st.error(str(exc))
            else: st.success('Administrator created. Please sign in.'); st.rerun()
    return True
